import json
import os
from datetime import datetime
from zoneinfo import ZoneInfo
import requests

API_KEY = os.environ.get("BACKPACK_TF_API_KEY")

PRICES_URL = "/".join(["https:/", "backpack.tf", "api", "IGetPrices", "v4"])
MARKET_PRICES_URL = "/".join(["https:/", "backpack.tf", "api", "IGetMarketPrices", "v1"])

TRACKED_ITEMS = [
    "Mann Co. Supply Crate Key",
    "Battle-Worn Robot KB-808",
    "Battle-Worn Robot Money Furnace",
    "Battle-Worn Robot Taunt Processor",
    "Reinforced Robot Bomb Stabilizer",
    "Reinforced Robot Emotion Detector",
    "Reinforced Robot Humor Suppression Pump",
    "Pristine Robot Brainstorm Bulb",
    "Pristine Robot Currency Digestor",
]

FALLBACK_PRICES = {
    "Pristine Robot Currency Digestor": 2.77,
    "Battle-Worn Robot Taunt Processor": 0.05,
}

FALLBACK_SPEC_WEAPON = 18.0


def convert_to_ref(value, currency, key_in_ref):
    if value is None:
        return None
    if currency == "keys":
        return value * key_in_ref
    if currency == "scrap":
        return value / 9.0
    if currency == "weapons":
        return value / 18.0
    return float(value)


def get_unique_price(item_data, key_in_ref):
    try:
        craftable = item_data["prices"]["6"]["Tradable"]["Craftable"]
        price_info = craftable[0] if isinstance(craftable, list) else craftable["0"]
        val = price_info.get("value", 0)
        curr = price_info.get("currency", "metal")
        return convert_to_ref(val, curr, key_in_ref), f"{val} {curr}"
    except (KeyError, TypeError):
        return None, ""


def get_top5_spec_weapons_from_bptf_market(key_in_ref, top_n=5):
    """Vytáhne 5 nejlevnějších Specialized Killstreak zbraní z backpack.tf IGetMarketPrices/v1."""
    print("Stahuji ceny Steam Marketu přes backpack.tf IGetMarketPrices/v1...")
    try:
        r = requests.get(MARKET_PRICES_URL, params={"key": API_KEY, "appid": 440}, timeout=30)
        r.raise_for_status()
        data = r.json()

        if not data.get("response", {}).get("success"):
            print("IGetMarketPrices chyba:", data.get("response", {}).get("message"))
            return []

        items = data["response"].get("items", {})

        # Zjistíme USD cenu klíče (v centech) pro přesný přepočet na ref
        key_info = items.get("Mann Co. Supply Crate Key", {})
        key_cents = key_info.get("value", 250)
        if not key_cents or key_cents <= 0:
            key_cents = 250

        found = []
        for name, info in items.items():
            # Hledáme hotové Specialized Killstreak zbraně (ne samotné Kity ani Fabricatory)
            if not name.startswith("Specialized Killstreak "):
                continue
            if name.endswith(" Kit") or "Fabricator" in name:
                continue

            cents = info.get("value", 0)
            quantity = info.get("quantity", 0)
            # Bereme jen položky, které jsou reálně v prodeji (quantity > 0) a stojí aspoň 5 ref
            if cents and cents > 0 and quantity > 0:
                price_ref = round((cents / key_cents) * key_in_ref, 2)
                if price_ref >= 5.0:
                    found.append((name, price_ref))

        found.sort(key=lambda x: x[1])
        return found[:top_n]
    except Exception as e:
        print(f"Chyba u IGetMarketPrices: {e}")
        return []


def main():
    if not API_KEY:
        raise ValueError("Chybí BACKPACK_TF_API_KEY v prostředí!")

    response = requests.get(PRICES_URL, params={"key": API_KEY}, timeout=30)
    response.raise_for_status()
    data = response.json()

    items_raw = data.get("response", {}).get("items", {})

    output = {
        "updated_at": datetime.now(ZoneInfo("Europe/Prague")).strftime("%d.%m.%Y %H:%M"),
        "key_in_ref": 60.0,
        "spec_weapon_ref": FALLBACK_SPEC_WEAPON,
        "cheapest_spec_weapons": [],
        "parts": {},
    }

    key_data = items_raw.get("Mann Co. Supply Crate Key")
    key_val, _ = get_unique_price(key_data, 60.0) if key_data else (None, "")
    key_in_ref = round(key_val, 2) if key_val and key_val > 0 else 60.0
    output["key_in_ref"] = key_in_ref

    for name in TRACKED_ITEMS:
        if name == "Mann Co. Supply Crate Key":
            continue

        item_data = items_raw.get(name)
        val_in_ref, raw_info = get_unique_price(item_data, key_in_ref) if item_data else (None, "")

        used_fallback = False
        if val_in_ref is None or val_in_ref <= 0:
            val_in_ref = FALLBACK_PRICES.get(name, 0.0)
            used_fallback = name in FALLBACK_PRICES

        final_val = round(val_in_ref, 2)
        output["parts"][name] = final_val
        print(f"{name}: {final_val} ref" + (f" [API: {raw_info}]" if not used_fallback else " (fallback)"))

    cheapest_5 = get_top5_spec_weapons_from_bptf_market(key_in_ref, top_n=5)

    if cheapest_5:
        avg_price = round(sum(price for _, price in cheapest_5) / len(cheapest_5), 2)
        output["spec_weapon_ref"] = avg_price
        output["cheapest_spec_weapons"] = [
            {"name": name, "price_ref": price} for name, price in cheapest_5
        ]
        print("\nTop 5 nejlevnějších Spec. KS zbraní:")
        for name, price in cheapest_5:
            print(f"  - {name}: {price} ref")
        print(f"Průměrná cena z top 5 uložená do kalkulačky: {avg_price} ref")
    else:
        print(f"\nNepodařilo se najít Spec. KS zbraně, použit fallback: {FALLBACK_SPEC_WEAPON} ref")

    with open("prices.json", "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    print("\nHotovo! prices.json aktualizován.")


if __name__ == "__main__":
    main()
