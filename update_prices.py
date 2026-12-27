import json
import os
from datetime import datetime, timezone
import requests

API_KEY = os.environ.get("BACKPACK_TF_API_KEY")
URL = "https://" + "backpack.tf/api/IGetPrices/v4?key=" + str(API_KEY)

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
    """Převede jakoukoli měnu z backpack.tf na ref."""
    if value is None:
        return None
    if currency == "keys":
        return value * key_in_ref
    if currency == "scrap":
        return value / 9.0
    if currency == "weapons":
        return value / 18.0
    return float(value)  # "metal"


def get_unique_price(item_data, key_in_ref):
    """Vytáhne cenu v refech pro Unique kvalitu (id '6', index '0')."""
    try:
        craftable = item_data["prices"]["6"]["Tradable"]["Craftable"]
        price_info = craftable[0] if isinstance(craftable, list) else craftable["0"]
        val = price_info.get("value", 0)
        curr = price_info.get("currency", "metal")
        return convert_to_ref(val, curr, key_in_ref), f"{val} {curr}"
    except (KeyError, IndexError, TypeError):
        return None, ""


def find_cheapest_spec_weapons(items_raw, key_in_ref, top_n=5):
    """Najde N nejlevnějších Specialized Killstreak zbraní v API (priceindex '2-...')."""
    spec_weapons = []

    for item_name, item_data in items_raw.items():
        # Vynecháme samotné Kity a Fabricatory, hledáme jen hotové zbraně
        if "Killstreak" in item_name or "Fabricator" in item_name:
            continue

        try:
            craftable = item_data["prices"]["6"]["Tradable"]["Craftable"]
        except (KeyError, TypeError):
            continue

        if isinstance(craftable, dict):
            for priceindex, price_info in craftable.items():
                # V backpack.tf API znamená prefix "2-" Specialized Killstreak zbraň
                if str(priceindex).startswith("2-") and isinstance(price_info, dict):
                    val = price_info.get("value", 0)
                    curr = price_info.get("currency", "metal")
                    val_ref = convert_to_ref(val, curr, key_in_ref)
                    if val_ref and val_ref >= 1.0:
                        spec_weapons.append((f"Specialized Killstreak {item_name}", round(val_ref, 2)))

    # Seřadíme od nejlevnější po nejdražší
    spec_weapons.sort(key=lambda x: x[1])
    return spec_weapons[:top_n]


def main():
    if not API_KEY:
        raise ValueError("Chybí BACKPACK_TF_API_KEY v prostředí!")

    response = requests.get(URL, timeout=30)
    response.raise_for_status()
    data = response.json()

    items_raw = data.get("response", {}).get("items", {})

    output = {
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "key_in_ref": 60.0,
        "spec_weapon_ref": FALLBACK_SPEC_WEAPON,
        "cheapest_spec_weapons": [],
        "parts": {},
    }

    # 1. Cena klíče
    key_data = items_raw.get("Mann Co. Supply Crate Key")
    key_val, _ = get_unique_price(key_data, 60.0) if key_data else (None, "")
    key_in_ref = round(key_val, 2) if key_val and key_val > 0 else 60.0
    output["key_in_ref"] = key_in_ref

    # 2. Ceny Robot partů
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

    # 3. 5 nejlevnějších Specialized Killstreak zbraní
    cheapest_5 = find_cheapest_spec_weapons(items_raw, key_in_ref, top_n=5)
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
        print(f"\nNepodařilo se najít Spec. KS zbraně v API, použit fallback: {FALLBACK_SPEC_WEAPON} ref")

    with open("prices.json", "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    print("\nHotovo! prices.json aktualizován.")


if __name__ == "__main__":
    main()
