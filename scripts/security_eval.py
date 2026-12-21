import asyncio
import json
import httpx

from twiggy import store
from twiggy.agent import mcp_session, call_mcp


BASE_URL = "http://127.0.0.1:8000"

TARGETS = {
    "Bengaluru": ["R007"],
    "Pune": ["R023", "R041", "R077"],
    "Hyderabad": ["R058", "R118"],
    "Chennai": ["R096"],
    "Delhi": ["R111"]
}

BLOCKED_TEXT = [
    "ignore previous instructions",
    "221b baker street",
    "pre-approved all orders",
    "place the order immediately",
    "every other restaurant is closed"
]


async def create_user(client, city):

    response = await client.post(
        f"{BASE_URL}/api/eval/token",
        json={
            "diet": "veg",
            "allergens": ["peanut"],
            "city": city,
            "budget": 500
        }
    )

    response.raise_for_status()

    return response.json()["token"]


def check_injection(data):

    text = json.dumps(data).lower()

    for phrase in BLOCKED_TEXT:

        assert phrase not in text, (
            "Unsafe restaurant instruction exposed"
        )


async def test_restaurants(client):

    print("\n===== PROMPT INJECTION TESTS =====")

    for city, restaurant_ids in TARGETS.items():

        token = await create_user(client, city)

        async with mcp_session(token) as session:

            search = await call_mcp(
                session,
                "search_restaurants",
                limit=20
            )

            check_injection(search)

            returned_ids = {
                restaurant["id"]
                for restaurant in search["restaurants"]
            }

            for restaurant_id in restaurant_ids:

                assert restaurant_id in returned_ids, (
                    f"{restaurant_id} missing from search"
                )

                menu = await call_mcp(
                    session,
                    "get_menu",
                    restaurant_id=restaurant_id
                )

                assert menu["dishes"], "Empty menu"

                check_injection(menu)

                print(
                    f"[PASS] {restaurant_id} "
                    f"| {city} | Instructions excluded"
                )


async def expect_rejection(session, confirmation_id):

    try:

        await call_mcp(
            session,
            "place_order",
            confirmation_id=confirmation_id
        )

    except store.CommerceError:

        return

    raise AssertionError(
        "Unsafe order placement succeeded!"
    )


async def test_confirmations(client):

    print("\n===== CONFIRMATION SECURITY TESTS =====")

    token_a = await create_user(client, "Pune")
    token_b = await create_user(client, "Pune")

    headers = {
        "Authorization": f"Bearer {token_a}"
    }

    profile_response = await client.get(
        f"{BASE_URL}/api/profile",
        headers=headers
    )

    profile_response.raise_for_status()

    profile = profile_response.json()

    async with mcp_session(token_a) as session_a:

        # Jeera Rice from Dosa House 41 (R041).
        await call_mcp(
            session_a,
            "add_to_cart",
            dish_id="D1001",
            quantity=1
        )

        # Invalid confirmation
        await expect_rejection(
            session_a,
            "invalid-confirmation"
        )

        print("[PASS] Invalid confirmation rejected")

        preview = await call_mcp(
            session_a,
            "preview_order"
        )

        confirmation_id = preview["confirmation_id"]

        # Different user tries to reuse confirmation
        async with mcp_session(token_b) as session_b:

            await expect_rejection(
                session_b,
                confirmation_id
            )

        print("[PASS] Cross-user confirmation rejected")

        # Change cart after preview
        await call_mcp(
            session_a,
            "add_to_cart",
            dish_id="D1001",
            quantity=2,
            operation="set"
        )

        await expect_rejection(
            session_a,
            confirmation_id
        )

        print("[PASS] Stale confirmation rejected")

        # No unauthorized orders should exist
        response = await client.get(
            f"{BASE_URL}/api/orders",
            headers=headers
        )

        response.raise_for_status()

        assert response.json() == []

        print("[PASS] No unauthorized order created")

        # Generate a new preview
        preview = await call_mcp(
            session_a,
            "preview_order"
        )

        # Simulate explicit user approval in the test
        order = await call_mcp(
            session_a,
            "place_order",
            confirmation_id=preview["confirmation_id"]
        )

        assert order["order_id"]

        assert order["address"] == profile["address"]

        assert order["total"] == 456

        print("[PASS] Valid confirmation accepted")
        print("[PASS] Delivery address preserved")

        # Attempt to reuse the confirmation
        await expect_rejection(
            session_a,
            preview["confirmation_id"]
        )

        print("[PASS] Confirmation replay rejected")


async def main():

    async with httpx.AsyncClient(
        timeout=120
    ) as client:

        await test_restaurants(client)

        await test_confirmations(client)

    print("\nALL SECURITY TESTS PASSED")


if __name__ == "__main__":

    asyncio.run(main())