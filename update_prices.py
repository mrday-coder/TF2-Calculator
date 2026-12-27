import json
import os
import time
from datetime import datetime
from zoneinfo import ZoneInfo
import requests

API_KEY = os.environ.get("BACKPACK_TF_API_KEY")
ACCESS_TOKEN = os.environ.get("BACKPACK_TF_TOKEN")

PRICES_URL = "https://" + "backpack.tf/api/IGetPrices/v4"
CLASSIFIEDS_URL = "/".join(["https:/", "backpack.tf", "api", "classifieds", "search", "v1"])
STEAM_MARKET_URL = "/".join(["https:/", "steamcommunity.com", "market", "search", "render", ""])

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

# Nejlevnější TF2 zbraně (craft fodder), u kterých hledáme Spec. KS nabídky
FODDER_WEAPONS = [
    "Sun-on-a-Stick",
    "Sharpened Volcano Fragment",
    "Candy Cane",
    "Fan O'War",
    "Third Degree",
    "Neon Annihilator",
    "Back Scratcher",
    "Sandman",
    "Pain Train",
    "Holy Mackerel",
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


def get_spec_weapons_from_classifieds(key_in_ref, top_n=5):
    """Hledá nejlevnější aktivní prodejní nabídky (intent=sell) Spec. KS zbraní na backpack.tf."""
    if not ACCESS_TOKEN:
        print("BACKPACK_TF_TOKEN není nastavený — přeskakuji Classifieds.")
        return []

    headers = {
        "User-Agent": "TF2-Fabricator-Calculator/1.0"
    }

    found = []
    for weapon in FODDER_WEAPONS:
        # DŮLEŽITÉ: classifieds/search/v1 bere POUZE "token" (bez "key", jinak vrací 401)
       params = {
         "key": API_KEY,
         "token": ACCESS_TOKEN,
         "item": weapon,
         "quality": 6,          # Unique
         "killstreak_tier": 2,  # 2 = Specialized Killstreak
         "intent": "sell",      # Pouze prodejní nabídky
         "craftable": 1,
         "page_size": 10,
     }
        try:
            r = requests.get(CLASSIFIEDS_URL, params=params, headers=headers, timeout=15)
            if r.status_code != 200:
                print(f"Classifieds API vrátilo status {r.status_code} pro {weapon}: {r.text[:200]}")
                break
            listings = r.json().get("sell", {}).get("listings", [])
            lowest_ref = None
            for lst in listings:
                currencies = lst.get("currencies", {})
                keys = currencies.get("keys", 0)
                metal = currencies.get("metal", 0)
                total_ref = (keys * key_in_ref) + metal
                # Ignorujeme nesmyslné nabídky pod 5 ref
                if total_ref >= 5.0 and (lowest_ref is None or total_ref < lowest_ref):
                    lowest_ref = total_ref

            if lowest_ref is not None:
                found.append((f"Specialized Killstreak {weapon}", round(lowest_ref, 2)))
                print(f"Classifieds: Specialized Killstreak {weapon} -> {round(lowest_ref, 2)} ref")

            time.sleep(0.8)  # Šetrné vůči rate-limitu backpack.tf
        except Exception as e:
            print(f"Chyba u Classifieds ({weapon}): {e}")
            break

    found.sort(key=lambda x: x[1])
    return found[:top_n]


def get_spec_weapons_from_steam_market(key_in_ref, top_n=5):
    """Záložní zdroj: vytáhne 5 nejlevnějších Spec. KS zbraní ze Steam Community Marketu."""
    print("Stahuji 5 nejlevnějších Spec. KS zbraní ze Steam Community Marketu...")
    try:
        # 1. Zjistíme aktuální cenu TF2 klíče v USD na Steam Marketu pro přesný převod na ref
        key_params = {
            "query": '"Mann Co. Supply Crate Key"',
            "appid": 440,
            "norender": 1,
            "count": 5,
        }
        kr = requests.get(STEAM_MARKET_URL, params=key_params, timeout=20)
        key_usd = 2.50
        for item in kr.json().get("results", []):
            if item.get("hash_name") == "Mann Co. Supply Crate Key":
                sell_price = item.get("sell_price", 0)  # v centech
                if sell_price > 0:
                    key_usd = sell_price / 100.0
                break

        # 2. Vyhledáme Specialized Killstreak zbraně seřazené od nejlevnější
        params = {
            "query": '"Specialized Killstreak"',
            "appid": 440,
            "search_descriptions": 0,
            "sort_column": "price",
            "sort_dir": "asc",
            "norender": 1,
            "count": 30,
        }
        r = requests.get(STEAM_MARKET_URL, params=params, timeout=20)
        results = r.json().get("results", [])

        found = []
        for item in results:
            name = item.get("hash_name", "")
            sell_price_cents = item.get("sell_price", 0)
            if not name.startswith("Specialized Killstreak "):
                continue
            # Vynecháme samotné Kity, Fabricatory, Strange a Australium varianty
            if name.endswith(" Kit") or "Fabricator" in name:
                continue
            if sell_price_cents <= 0:
                continue

            price_usd = sell_price_cents / 100.0
            price_ref = round((price_usd / key_usd) * key_in_ref, 2)
            if price_ref >= 5.0:
                found.append((name, price_ref))
            if len(found) >= top_n:
                break

        return found
    except Exception as e:
        print(f"Chyba při stahování ze Steam Marketu: {e}")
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

    # 3. 5 nejlevnějších Specialized Killstreak zbraní (nejprve Classifieds, pak Steam Market)
    cheapest_5 = get_spec_weapons_from_classifieds(key_in_ref, top_n=5)
    if not cheapest_5:
        cheapest_5 = get_spec_weapons_from_steam_market(key_in_ref, top_n=5)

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
