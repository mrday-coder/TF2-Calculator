import json
import os
from datetime import datetime, timezone
import requests

API_KEY = os.environ.get("BACKPACK_TF_API_KEY")
URL = f"https://backpack.tf/api/IGetPrices/v4?key={API_KEY}"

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

# Záložní ceny v refech pro případ, že API vrátí 0, zápornou hodnotu nebo položka chybí
FALLBACK_PRICES = {
    "Pristine Robot Currency Digestor": 2.77,
    "Battle-Worn Robot Taunt Processor": 0.05,
}


def get_unique_price(item_data):
    """Vytáhne cenu a měnu pro Unique kvalitu (id '6')."""
    try:
        price_info = item_data["prices"]["6"]["Tradable"]["Craftable"][0]
        value = price_info.get("value", 0)
        currency = price_info.get("currency", "metal")
        return {"value": value, "currency": currency}
    except (KeyError, IndexError, TypeError):
        return None


def main():
    if not API_KEY:
        raise ValueError("Chybí BACKPACK_TF_API_KEY v prostředí!")

    response = requests.get(URL, timeout=30)
    response.raise_for_status()
    data = response.json()

    items_raw = data.get("response", {}).get("items", {})

    output = {
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "key_in_ref": None,
        "parts": {},
    }

    # Nejprve zjistíme cenu klíče v refech pro převody
    key_data = items_raw.get("Mann Co. Supply Crate Key")
    key_price = get_unique_price(key_data) if key_data else None
    key_in_ref = key_price["value"] if key_price else 60.0
    output["key_in_ref"] = key_in_ref

    for name in TRACKED_ITEMS:
        if name == "Mann Co. Supply Crate Key":
            continue

        item_data = items_raw.get(name)
        price = get_unique_price(item_data) if item_data else None

        val_in_ref = None
        raw_info = ""

        if price and price.get("value") is not None:
            raw_val = price["value"]
            curr = price.get("currency")
            raw_info = f" [API: {raw_val} {curr}]"

            if curr == "keys":
                val_in_ref = raw_val * key_in_ref
            elif curr == "scrap":
                val_in_ref = raw_val / 9.0
            elif curr == "weapons":
                val_in_ref = raw_val / 18.0
            else:  # "metal" (ref)
                val_in_ref = raw_val

        used_fallback = False
        if val_in_ref is None or val_in_ref <= 0:
            val_in_ref = FALLBACK_PRICES.get(name, 0.0)
            used_fallback = name in FALLBACK_PRICES

        final_val = round(val_in_ref, 2)
        output["parts"][name] = final_val
        print(
            f"{name}: {final_val} ref"
            + (raw_info if not used_fallback else " (fallback)")
        )

    with open("prices.json", "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    print("Hotovo! prices.json aktualizován.")


if __name__ == "__main__":
    main()
