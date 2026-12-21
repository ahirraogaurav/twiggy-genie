import json
from pathlib import Path
from collections import Counter

# Dataset location
DATA_DIR = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "twiggy_genie_v1"
)

# Load JSON files
def load_json(filename):
    with open(
        DATA_DIR / filename,
        encoding="utf-8"
    ) as file:
        return json.load(file)


restaurants = load_json("restaurants.json")
dishes = load_json("dishes.json")
intents = load_json("intents.json")

print("\n===== TWIGGY GENIE DATASET =====")

# Basic statistics
print("Total restaurants:", len(restaurants))
print("Total dishes:", len(dishes))
print("Total intents:", len(intents))

# Supported cities
print("\n===== RESTAURANTS BY CITY =====")
for city, count in Counter(
    r["city"] for r in restaurants
).items():
    print(city, ":", count)

# Diet distribution
print("\n===== DIET TYPES =====")
for diet, count in Counter(
    d["veg_type"] for d in dishes
).items():
    print(diet, ":", count)

# Allergens
print("\n===== ALLERGENS =====")
allergens = Counter(
    allergen
    for dish in dishes
    for allergen in dish["allergens"]
)

for name, count in allergens.items():
    print(name, ":", count)

# Price range
prices = [d["price"] for d in dishes]

print("\n===== PRICE ANALYSIS =====")
print("Minimum price:", min(prices))
print("Maximum price:", max(prices))
print("Average price:", round(
    sum(prices) / len(prices), 2
))

# Verify restaurant and dish relationships
restaurant_ids = {
    r["id"] for r in restaurants
}

invalid_dishes = [
    d["id"] for d in dishes
    if d["restaurant_id"] not in restaurant_ids
]

print("\n===== DATA VALIDATION =====")
print("Invalid restaurant references:",
      len(invalid_dishes))

# Sample records
print("\n===== SAMPLE RESTAURANT =====")
print(json.dumps(restaurants[0], indent=4))

print("\n===== SAMPLE DISH =====")
print(json.dumps(dishes[0], indent=4))

print("\n===== SAMPLE USER INTENT =====")
print(json.dumps(intents[0], indent=4))