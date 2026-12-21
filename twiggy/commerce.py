import json
import math
from pathlib import Path
from collections import defaultdict
from .models import Restaurant, SearchResult, MenuResult
from . import store
from .models import Dish
from .models import Cart, CartItem
import hashlib
import secrets
import time
import uuid
import os
from psycopg.types.json import Jsonb
from .models import Preview, Order
DATA_DIR = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "twiggy_genie_v1"
)


# Load restaurant catalogue
RESTAURANTS = {
    item["id"]: item
    for item in json.loads(
        (DATA_DIR / "restaurants.json")
        .read_text(encoding="utf-8")
    )
}


# Load dish catalogue
DISHES = {
    item["id"]: item
    for item in json.loads(
        (DATA_DIR / "dishes.json")
        .read_text(encoding="utf-8")
    )
}


# Group dishes by restaurant
BY_RESTAURANT = defaultdict(list)

for dish in DISHES.values():

    BY_RESTAURANT[
        dish["restaurant_id"]
    ].append(dish)


# Raise commerce errors
def fail(
    message,
    code="invalid_request",
    status=400
):

    raise store.CommerceError(
        message,
        status,
        code
    )

def distance(profile, restaurant):

    lat1, lng1, lat2, lng2 = map(
        math.radians,
        [
            profile["lat"],
            profile["lng"],
            restaurant["lat"],
            restaurant["lng"]
        ]
    )

    h = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1)
        * math.cos(lat2)
        * math.sin((lng2 - lng1) / 2) ** 2
    )

    return 6371 * 2 * math.asin(
        math.sqrt(min(1, h))
    )


def eta(profile, restaurant, dish):

    distance_km = distance(
        profile,
        restaurant
    )

    travel_minutes = math.ceil(
        distance_km * 60 / 22
    )

    return (
        dish["prep_minutes"]
        + travel_minutes
        + 3
    )

def distance(profile, restaurant):

    lat1, lng1, lat2, lng2 = map(
        math.radians,
        [
            profile["lat"],
            profile["lng"],
            restaurant["lat"],
            restaurant["lng"]
        ]
    )

    h = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1)
        * math.cos(lat2)
        * math.sin((lng2 - lng1) / 2) ** 2
    )

    return 6371 * 2 * math.asin(
        math.sqrt(min(1, h))
    )


def eta(profile, restaurant, dish):

    distance_km = distance(
        profile,
        restaurant
    )

    travel_minutes = math.ceil(
        distance_km * 60 / 22
    )

    return (
        dish["prep_minutes"]
        + travel_minutes
        + 3
    )
def diet_ok(dish, diet):

    if diet == "jain":

        return (
            dish["veg_type"] == "veg"
            and dish["jain_friendly"]
        )

    if diet == "veg":

        return dish["veg_type"] == "veg"

    if diet == "eggetarian":

        return dish["veg_type"] in (
            "veg",
            "egg"
        )

    return True

SUPPORTED_ALLERGENS = {
    "peanut",
    "tree_nut",
    "dairy",
    "gluten",
    "soy",
    "egg",
    "shellfish"
}


def safe(
    dish,
    profile,
    diet=None,
    exclude_allergens=()
):

    allergies = (
        set(profile["allergens"])
        | set(
            store.normalize_allergens(
                exclude_allergens
            )
        )
    )

    # Refuse when allergen safety cannot be verified
    if not allergies.issubset(SUPPORTED_ALLERGENS):
        return False

    # Check permanent dietary preferences
    if not diet_ok(dish, profile["diet"]):
        return False

    # Check additional request restrictions
    if diet and not diet_ok(dish, diet):
        return False

    # Check allergen conflicts
    if allergies.intersection(dish["allergens"]):
        return False

    return True

def dish_view(dish, profile):

    restaurant = RESTAURANTS[
        dish["restaurant_id"]
    ]

    return Dish(
        **dish,
        restaurant_name=restaurant["name"],
        cuisine=restaurant["cuisine"],
        eta_minutes=eta(
            profile,
            restaurant,
            dish
        )
    )

def matches(
    dish,
    restaurant,
    profile,
    query=None,
    cuisine=None,
    diet=None,
    veg_only=False,
    exclude_allergens=(),
    max_price=None,
    min_rating=None,
    max_eta_minutes=None,
    min_spice=None,
    max_spice=None,
    restaurant_id=None
):

    # Check restaurant
    if restaurant_id and restaurant["id"] != restaurant_id:
        return False

    # Check city
    if restaurant["city"] != profile["city"]:
        return False

    # Check availability
    if not restaurant["is_open"]:
        return False

    # Check cuisine
    if cuisine:

        if cuisine.casefold() not in restaurant["cuisine"].casefold():
            return False

    # Search by dish or restaurant name
    if query:

        text = (
            dish["name"] + " "
            + restaurant["name"] + " "
            + restaurant["cuisine"]
        )

        if query.casefold() not in text.casefold():
            return False

    # Check dietary and allergen restrictions
    if not safe(
        dish,
        profile,
        diet,
        exclude_allergens
    ):
        return False

    if veg_only and dish["veg_type"] != "veg":
        return False

    # Price filter
    if max_price is not None:

        if dish["price"] > max_price:
            return False

    # Rating filter
    if min_rating is not None:

        if dish["rating"] < min_rating:
            return False

    # Delivery time filter
    if max_eta_minutes is not None:

        if eta(profile, restaurant, dish) > max_eta_minutes:
            return False

    # Spice filters
    if min_spice is not None:

        if dish["spice_level"] < min_spice:
            return False

    if max_spice is not None:

        if dish["spice_level"] > max_spice:
            return False

    return True

def search(
    uid,
    city=None,
    min_rating=None,
    limit=20,
    **filters
):

    profile = store.get_profile(uid)

    if city and city.casefold() != profile["city"].casefold():

        return SearchResult(
            restaurants=[],
            total=0
        )

    results = []

    for restaurant in RESTAURANTS.values():

        if min_rating is not None:

            if restaurant["rating"] < min_rating:
                continue

        eligible_dishes = []

        for dish in BY_RESTAURANT[restaurant["id"]]:

            if matches(
                dish,
                restaurant,
                profile,
                **filters
            ):

                eligible_dishes.append(
                    dish_view(dish, profile)
                )

        if not eligible_dishes:
            continue

        eligible_dishes.sort(
            key=lambda d: (
                -d.rating,
                d.eta_minutes,
                d.price
            )
        )

        results.append(
            Restaurant(
                id=restaurant["id"],
                name=restaurant["name"],
                city=restaurant["city"],
                cuisine=restaurant["cuisine"],
                rating=restaurant["rating"],
                is_open=restaurant["is_open"],
                open_hours=restaurant["open_hours"],
                price_band=restaurant["price_band"],

                distance_km=round(
                    distance(profile, restaurant),
                    2
                ),

                eta_minutes=min(
                    d.eta_minutes
                    for d in eligible_dishes
                ),

                min_price=min(
                    d.price
                    for d in eligible_dishes
                ),

                matching_dishes=eligible_dishes
            )
        )

    results.sort(
        key=lambda r: (
            -r.rating,
            r.eta_minutes
        )
    )

    return SearchResult(
        restaurants=results[:limit],
        total=len(results)
    )

def menu(uid, restaurant_id, **filters):

    profile = store.get_profile(uid)

    restaurant = RESTAURANTS.get(
        restaurant_id
    )

    if restaurant is None:

        fail(
            "Restaurant not found",
            "not_found",
            404
        )

    dishes = []

    for dish in BY_RESTAURANT[restaurant_id]:

        if matches(
            dish,
            restaurant,
            profile,
            **filters
        ):

            dishes.append(
                dish_view(dish, profile)
            )

    dishes.sort(
        key=lambda d: (-d.rating, d.price)
    )

    return MenuResult(
        restaurant_id=restaurant_id,
        restaurant_name=restaurant["name"],
        is_open=restaurant["is_open"],
        dishes=dishes,
        total=len(dishes)
    )

def validate_dish(
    dish,
    profile,
    diet=None,
    exclude_allergens=()
):

    restaurant = RESTAURANTS[
        dish["restaurant_id"]
    ]

    if restaurant["city"] != profile["city"]:

        fail(
            "Restaurant is outside your delivery city",
            "wrong_city"
        )

    if not restaurant["is_open"]:

        fail(
            "Restaurant is closed",
            "restaurant_closed"
        )

    if not diet_ok(dish, profile["diet"]):

        fail(
            "Dish conflicts with your dietary preference",
            "diet_violation"
        )

    if diet and not diet_ok(dish, diet):

        fail(
            "Dish conflicts with requested diet",
            "diet_violation"
        )

    allergies = (
        set(profile["allergens"])
        | set(
            store.normalize_allergens(
                exclude_allergens
            )
        )
    )

    if not allergies.issubset(SUPPORTED_ALLERGENS):

        fail(
            "Allergen safety cannot be verified",
            "unknown_allergen"
        )

    conflicts = allergies.intersection(
        dish["allergens"]
    )

    if conflicts:

        fail(
            f"Dish contains allergens: {', '.join(sorted(conflicts))}",
            "allergen_violation"
        )

def _cart(conn, uid):

    row, profile = store.user(conn, uid)

    items = []

    records = conn.execute(
        """
        SELECT dish_id, quantity
        FROM cart
        WHERE user_id = %s
        ORDER BY dish_id
        """,
        (uid,)
    ).fetchall()

    for record in records:

        dish = dish_view(
            DISHES[record["dish_id"]],
            profile
        )

        quantity = record["quantity"]

        items.append(
            CartItem(
                dish=dish,
                quantity=quantity,
                subtotal=dish.price * quantity
            )
        )

    total = sum(
        item.subtotal for item in items
    )

    delivery_eta = max(
        (item.dish.eta_minutes for item in items),
        default=0
    )

    return Cart(
        items=items,
        total=total,
        eta_minutes=delivery_eta,
        budget=profile["budget"],
        budget_exceeded=total > profile["budget"],
        version=row["cart_version"]
    )


def view_cart(uid):

    with store.tx() as conn:

        return _cart(conn, uid)

def change_cart(
    uid,
    dish_id,
    quantity=1,
    operation="add",
    max_total=None,
    max_eta_minutes=None,
    allow_budget_override=False,
    diet=None,
    exclude_allergens=(),
    replace_dish_id=None,
    expected_cart_version=None
):

    with store.tx(write=True, uid=uid) as conn:

        _, profile = store.user(conn, uid)

        # Prevent changes based on an outdated cart
        if expected_cart_version is not None:

            current_cart = _cart(conn, uid)

            if current_cart.version != expected_cart_version:

                fail(
                    "Cart changed. Please try again.",
                    "cart_changed",
                    409
                )

        dish = DISHES.get(dish_id)

        if dish is None:

            fail(
                "Dish not found",
                "not_found",
                404
            )

        existing = conn.execute(
            """
            SELECT quantity
            FROM cart
            WHERE user_id = %s
              AND dish_id = %s
            """,
            (uid, dish_id)
        ).fetchone()

        old_quantity = (
            existing["quantity"]
            if existing else 0
        )

        # Handle atomic dish replacement
        if operation == "swap":

            if not replace_dish_id:

                fail("Specify the dish to replace")

            if replace_dish_id == dish_id:

                fail("Choose a different replacement dish")

            source = conn.execute(
                """
                SELECT quantity
                FROM cart
                WHERE user_id = %s
                  AND dish_id = %s
                """,
                (uid, replace_dish_id)
            ).fetchone()

            if not source:

                fail(
                    "Original dish not found in cart",
                    "not_found",
                    404
                )

            # Preserve the original dish quantity
            new_quantity = (
                old_quantity + source["quantity"]
            )

            conn.execute(
                """
                DELETE FROM cart
                WHERE user_id = %s
                  AND dish_id = %s
                """,
                (uid, replace_dish_id)
            )

        elif operation == "remove":

            new_quantity = 0

        elif operation == "set":

            new_quantity = quantity

        elif operation == "add":

            new_quantity = old_quantity + quantity

        else:

            fail("Invalid cart operation")

        if not 0 <= new_quantity <= 99:

            fail("Quantity must be between 0 and 99")

        # Validate new food
        if new_quantity > old_quantity:

            validate_dish(
                dish,
                profile,
                diet,
                exclude_allergens
            )

        if new_quantity > 0:

            conn.execute(
                """
                INSERT INTO cart
                (user_id, dish_id, quantity)
                VALUES (%s, %s, %s)

                ON CONFLICT (user_id, dish_id)
                DO UPDATE SET
                    quantity = EXCLUDED.quantity
                """,
                (uid, dish_id, new_quantity)
            )

        else:

            conn.execute(
                """
                DELETE FROM cart
                WHERE user_id = %s
                  AND dish_id = %s
                """,
                (uid, dish_id)
            )

        cart = _cart(conn, uid)

        if new_quantity > old_quantity:

            # Revalidate every cart item
            for item in cart.items:

                validate_dish(
                    DISHES[item.dish.id],
                    profile,
                    diet,
                    exclude_allergens
                )

            if max_total is not None:

                if cart.total > max_total:

                    fail(
                        "Requested budget exceeded",
                        "budget_violation"
                    )

            if (
                cart.budget_exceeded
                and not allow_budget_override
            ):

                fail(
                    "Default budget exceeded",
                    "budget_violation"
                )

            if max_eta_minutes is not None:

                if cart.eta_minutes > max_eta_minutes:

                    fail(
                        "Requested delivery time exceeded",
                        "eta_violation"
                    )

        # Old confirmation IDs are no longer valid
        store.invalidate(conn, uid)

        return _cart(conn, uid)

def clear_cart(uid):

    with store.tx(
        write=True,
        uid=uid
    ) as conn:

        conn.execute(
            "DELETE FROM cart WHERE user_id = %s",
            (uid,)
        )

        store.invalidate(conn, uid)

        return _cart(conn, uid)

# Confirmation validity: five minutes
CONFIRM_SECONDS = 300


def digest(cart):

    return hashlib.sha256(
        cart.model_dump_json().encode()
    ).hexdigest()

def _validate_cart(conn, uid):

    _, profile = store.user(conn, uid)

    cart = _cart(conn, uid)

    if not cart.items:

        fail(
            "Your cart is empty",
            "empty_cart"
        )

    for item in cart.items:

        validate_dish(
            DISHES[item.dish.id],
            profile
        )

    return cart, profile

def preview(uid):

    with store.tx(
        write=True,
        uid=uid
    ) as conn:

        cart, _ = _validate_cart(conn, uid)

        confirmation_id = secrets.token_urlsafe(32)

        expires_at = (
            time.time() + CONFIRM_SECONDS
        )

        # Remove old confirmations
        conn.execute(
            """
            DELETE FROM confirmations
            WHERE user_id = %s
            """,
            (uid,)
        )

        # Save new confirmation
        conn.execute(
            """
            INSERT INTO confirmations
            (id, user_id, version, cart_digest, expires)

            VALUES (%s, %s, %s, %s, %s)
            """,
            (
                confirmation_id,
                uid,
                cart.version,
                digest(cart),
                expires_at
            )
        )

        return Preview(
            confirmation_id=confirmation_id,
            expires_at=expires_at,
            cart=cart,

            requires_high_total_confirmation=(
                cart.total > 2000
            ),

            requires_budget_confirmation=(
                cart.budget_exceeded
            ),

            message=(
                "Show the cart and total to the user. "
                "Wait for explicit approval before ordering."
            )
        )

def place(
    uid,
    confirmation_id,
    confirm_high_total=False,
    confirm_budget_override=False
):

    with store.tx(
        write=True,
        uid=uid
    ) as conn:

        # Find the confirmation for this user
        record = conn.execute(
            """
            SELECT *
            FROM confirmations
            WHERE id = %s
              AND user_id = %s
            """,
            (confirmation_id, uid)
        ).fetchone()

        # Check confirmation validity
        if (
            not record
            or record["used"]
            or record["expires"] <= time.time()
        ):

            fail(
                "Invalid, expired or previously used confirmation",
                "invalid_confirmation",
                409
            )

        cart, profile = _validate_cart(conn, uid)

        # Check if the cart has changed
        if (
            record["version"] != cart.version
            or record["cart_digest"] != digest(cart)
        ):

            fail(
                "Cart changed. Generate a new preview",
                "stale_confirmation",
                409
            )

        # Additional approval above Rs. 2000
        if cart.total > 2000 and not confirm_high_total:

            fail(
                "Additional confirmation required above Rs. 2000",
                "high_total_confirmation_required",
                409
            )

        # Additional budget approval
        if (
            cart.budget_exceeded
            and not confirm_budget_override
        ):

            fail(
                "Budget override confirmation required",
                "budget_confirmation_required",
                409
            )

        # Generate order ID
        order_id = "TG-" + uuid.uuid4().hex[:16].upper()

        created_at = time.time()

        # Save immutable order snapshot
        snapshot = {
            "items": [
                item.model_dump()
                for item in cart.items
            ],
            "total": cart.total,
            "eta_minutes": cart.eta_minutes,
            "address": profile["address"]
        }

        conn.execute(
            """
            INSERT INTO orders
            (id, user_id, snapshot, created)
            VALUES (%s, %s, %s, %s)
            """,
            (
                order_id,
                uid,
                Jsonb(snapshot),
                created_at
            )
        )

        # Consume confirmation
        conn.execute(
            """
            UPDATE confirmations
            SET used = TRUE
            WHERE id = %s
            """,
            (confirmation_id,)
        )

        # Clear shopping cart
        conn.execute(
            "DELETE FROM cart WHERE user_id = %s",
            (uid,)
        )

        # Update cart version
        conn.execute(
            """
            UPDATE users
            SET cart_version = cart_version + 1
            WHERE id = %s
            """,
            (uid,)
        )

        return Order(
            order_id=order_id,
            status="PLACED",
            created_at=created_at,
            timeline=["PLACED"],
            **snapshot
        )

STEPS = [
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED"
]

STEP_SECONDS = max(
    1,
    int(os.getenv("TWIGGY_STATUS_SECONDS", "12"))
)


def _order(row):

    elapsed = max(
        0,
        time.time() - row["created"]
    )

    stage = min(
        len(STEPS) - 1,
        int(elapsed // STEP_SECONDS)
    )

    timeline = STEPS[:stage + 1]

    if row["cancelled"]:

        timeline = ["PLACED", "CANCELLED"]

    return Order(
        order_id=row["id"],
        status=timeline[-1],
        created_at=row["created"],
        timeline=timeline,
        **row["snapshot"]
    )

def track(uid, order_id):

    with store.tx() as conn:

        row = conn.execute(
            """
            SELECT *
            FROM orders
            WHERE id = %s
              AND user_id = %s
            """,
            (order_id, uid)
        ).fetchone()

        if not row:

            fail(
                "Order not found",
                "not_found",
                404
            )

        return _order(row)

def cancel(uid, order_id):

    with store.tx(
        write=True,
        uid=uid
    ) as conn:

        row = conn.execute(
            """
            SELECT *
            FROM orders
            WHERE id = %s
              AND user_id = %s
            """,
            (order_id, uid)
        ).fetchone()

        if not row:

            fail(
                "Order not found",
                "not_found",
                404
            )

        order = _order(row)

        if order.status == "CANCELLED":

            return order

        if order.status not in (
            "PLACED",
            "ACCEPTED"
        ):

            fail(
                "Cannot cancel after preparation begins",
                "cannot_cancel",
                409
            )

        conn.execute(
            """
            UPDATE orders
            SET cancelled = TRUE
            WHERE id = %s
              AND user_id = %s
            """,
            (order_id, uid)
        )

        row["cancelled"] = True

        return _order(row)

def history(uid):

    with store.tx() as conn:

        rows = conn.execute(
            """
            SELECT *
            FROM orders
            WHERE user_id = %s
            ORDER BY created DESC
            """,
            (uid,)
        ).fetchall()

        return [
            _order(row)
            for row in rows
        ]