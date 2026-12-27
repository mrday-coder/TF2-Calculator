import json
import os
from datetime import datetime
from zoneinfo import ZoneInfo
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

CHEAP_WEAPONS_DEFINDEX = {
    "349": "Sun-on-a-Stick",
    "348": "Sharpened Volcano Fragment",
    "317": "Candy Cane",
    "355": "Fan O'War",
    "593": "Third Degree",
    "466": "Neon Annihilator",
    "326": "Back Scratcher",
    "44": "Sandman",
    "450": "Atomizer",
    "357": "Half-Zatoichi",
    "327": "Claidheamh Mòr",
    "404": "Persian Persuader",
    "154": "Pain Train",
    "416": "Market Gardener",
    "131": "Chargin' Targe",
    "406": "Splendid Screen",
    "1099": "Tide Turner",
    "237": "Rocket Jumper",
    "265": "Sticky Jumper",
    "424": "Tomislav",
    "312": "Brass Beast",
    "41": "Natascha",
    "811": "Huo-Long Heater",
    "141": "Frontier Justice",
    "527": "Widowmaker",
    "588": "Pomson 6000",
    "140": "Wrangler",
    "329": "Jag",
    "589": "Eureka Effect",
    "36": "Blutsauger",
    "305": "Crusader's Crossbow",
    "412": "Overdose",
    "37": "Ubersaw",
    "173": "Vita-Saw",
    "304": "Amputator",
    "413": "Solemn Vow",
    "56": "Huntsman",
    "402": "Bazaar Bargain",
    "752": "Hitman's Heatmaker",
    "1098": "Classic",
    "58": "Jarate",
    "231": "Darwin's Danger Shield",
    "642": "Cozy Camper",
    "171": "Tribalman's Shiv",
    "232": "Bushwacka",
    "401": "Shahanshah",
    "61": "Ambassador",
    "224": "L'Etranger",
    "460": "Enforcer",
    "525": "Diamondback",
    "225": "Your Eternal Reward",
    "356": "Conniver's Kunai",
    "461": "Big Earner",
    "649": "Spy-cicle",
}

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
    return float(value)

def get_unique_price(item_data, key_in_ref):
    """Vytáhne cenu v refech pro Unique kvalitu (id '6', index '0')."""
    try:
        craftable = item_data["prices"]["6"]["Tradable"]["Craftable"]
        price_info = craftable[0] if isinstance(craftable, list) else craftable["0"]
        val = price_info.get("value", 0)
        curr = price_info.get("currency", "metal")
        return convert_to_ref(val, curr, key_in_ref), f"{val} {curr}"
    except (KeyError, TypeError):
        return None, ""

def find_cheapest_spec_weapons(items_raw, key_in_ref, top_n=5):
    """Projde všechny položky s 'Specialized Killstreak' v API a vypíše diagnostiku."""
    spec_weapons = []

    # Diagnostika: vypíšeme do logu GitHub Actions všechny položky obsahující "Killstreak"
    ks_keys = [k for k in items_raw.keys() if "Killstreak" in k]
    print("Nalezené KS klíče v API:", ks_keys)
    if "Specialized Killstreak Kit" in items_raw:
        print("Ukázka struktury Specialized Killstreak Kit:", str(items_raw["Specialized Killstreak Kit"])[:500])

    kit_data = items_raw.get("Specialized Killstreak Kit", {})
    prices_root = kit_data.get("prices", {})

    # Projdeme všechny kvality (např. "6" Unique), obchodovatelnost a craftovatelnost
    for quality, tradable_dict in prices_root.items():
        if not isinstance(tradable_dict, dict):
            continue
        for tradable_state, craft_dict in tradable_dict.items():
            if not isinstance(craft_dict, dict):
                continue
            for craft_state, index_dict in craft_dict.items():
                if not isinstance(index_dict, dict):
                    continue
                for defindex, price_info in index_dict.items():
                    # Někdy je price_info slovník, jindy seznam slovníků
                    info = price_info[0] if isinstance(price_info, list) and price_info else price_info
                    if not isinstance(info, dict):
                        continue
                    val = info.get("value", 0)
                    curr = info.get("currency", "metal")
                    val_ref = convert_to_ref(val, curr, key_in_ref)
                    if val_ref and val_ref >= 1.0:
                        w_name = CHEAP_WEAPONS_DEFINDEX.get(str(defindex), f"Weapon #{defindex}")
                        spec_weapons.append((f"Specialized Killstreak {w_name}", round(val_ref, 2)))

    unique_weapons = {}
    for name, price in spec_weapons:
        if name not in unique_weapons or price < unique_weapons[name]:
            unique_weapons[name] = price

    return sorted(unique_weapons.items(), key=lambda x: x[1])[:top_n]
def main():
    if not API_KEY:
        raise ValueError("Chybí BACKPACK_TF_API_KEY v prostředí!")

    response = requests.get(URL, timeout=30)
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

    # 3. 5 nejlevnějších Specialized Killstreak zbraní/kitů
    cheapest_5 = find_cheapest_spec_weapons(items_raw, key_in_ref, top_n=5)
    if cheapest_5:
        avg_price = round(sum(price for _, price in cheapest_5) / len(cheapest_5), 2)
        output["spec_weapon_ref"] = avg_price
        output["cheapest_spec_weapons"] = [
            {"name": name, "price_ref": price} for name, price in cheapest_5
        ]
        print("\nTop 5 nejlevnějších Spec. KS položek:")
        for name, price in cheapest_5:
            print(f"  - {name}: {price} ref")
        print(f"Průměrná cena z top 5 uložená do kalkulačky: {avg_price} ref")
    else:
        print(f"\nNepodařilo se najít Spec. KS položky v API, použit fallback: {FALLBACK_SPEC_WEAPON} ref")

    with open("prices.json", "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    print("\nHotovo! prices.json aktualizován.")

if __name__ == "__main__":
    main()
