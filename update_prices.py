import json
import os
import time
from datetime import datetime
from zoneinfo import ZoneInfo
import requests

API_KEY = os.environ.get("BACKPACK_TF_API_KEY")

PRICES_URL = "/".join(["https:/", "backpack.tf", "api", "IGetPrices", "v4"])
STEAM_PRICE_URL = "/".join(["https:/", "steamcommunity.com", "market", "priceoverview", ""])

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

# 8 dlouhodobě nejlevnějších Specialized Killstreak zbraní (craft fodder)
CANDIDATE_SPEC_WEAPONS = [
    "Specialized Killstreak Sun-on-a-Stick",
    "Specialized Killstreak Sharpened Volcano Fragment",
    "Specialized Killstreak Candy Cane",
    "Specialized Killstreak Fan O'War",
    "Specialized Killstreak Third Degree",
    "Specialized Killstreak Neon Annihilator",
    "Specialized Killstreak Back Scratcher",
    "Specialized Killstreak Sandman",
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


def parse_steam_usd(price_str):
    """Převede řetězec např. '$1.25' nebo '$0.85 USD' na float."""
    if not price_str:
        return None
    cleaned = "".join(ch for ch in price_str if ch.isdigit() or ch == ".")
    try:
        return float(cleaned) if cleaned else None
    except ValueError:
        return None


def get_steam_item_usd(market_hash_name):
    """Stáhne nejnižší aktuální cenu jedné položky ze Steam Market priceoverview."""
    params = {
        "appid": 440,
        "currency": 1,  # 1 = USD
        "market_hash_name": market_hash_name,
    }
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
    }
    try:
        r = requests.get(STEAM_PRICE_URL, params=params, headers=headers, timeout=15)
        if r.status_code != 200:
            return None
        data = r.json()
        if not data.get("success"):
            return None
        raw_price = data.get("lowest_price") or data.get("median_price")
        return parse_steam_usd(raw_price)
    except Exception:
        return None


def get_top5_spec_weapons(key_in_ref, top_n=5):
    """Zjistí ceny kandidátních Spec. KS zbraní přes Steam priceoverview a vybere 5 nejlevnějších."""
    print("Zjišťuji ceny Spec. KS zbraní přes Steam Market priceoverview...")
    key_usd = get_steam_item_usd("Mann Co. Supply Crate Key")
    if not key_usd or key_usd <= 0:
        print("Nepodařilo se zjistit USD cenu klíče ze Steam Marketu, používám 2.50 USD.")
        key_usd = 2.50
    else:
        print(f"Cena klíče na Steam Marketu: ${key_usd:.2f}")

    found = []
    for weapon_name in CANDIDATE_SPEC_WEAPONS:
        time.sleep(1.2)  # Pauza, aby Steam neomezil požadavky
        usd = get_steam_item_usd(weapon_name)
        if usd and usd > 0:
            price_ref = round((usd / key_usd) * key_in_ref, 2)
            found.append((weapon_name, price_ref))
            print(f"  {weapon_name}: ${usd:.2f} -> {price_ref} ref")

    found.sort(key=lambda x: x[1])
    return found[:top_n]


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

    cheapest_5 = get_top5_spec_weapons(key_in_ref, top_n=5)

    if cheapest_5:
        avg_price = round(sum(price for _, price in cheapest_5) / len(cheapest_5), 2)
        output["spec_weapon_ref"] = avg_price
        output["cheapest_spec_weapons"] = [
            {"name": name, "price_ref": price} for name, price in cheapest_5
        ]
        print(f"\nPrůměrná cena z top 5 uložená do kalkulačky: {avg_price} ref")
    else:
        print(f"\nNepodařilo se najít Spec. KS zbraně, použit fallback: {FALLBACK_SPEC_WEAPON} ref")

    with open("prices.json", "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    print("\nHotovo! prices.json aktualizován.")


if __name__ == "__main__":
    main()
