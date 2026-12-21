import os
import asyncio
from typing import Literal
from typing import Annotated
from pydantic import Field
from mcp.server.transport_security import TransportSecuritySettings
from mcp.server.fastmcp import FastMCP
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings
from mcp.server.auth.middleware.auth_context import (
    get_access_token
)
from mcp.server.transport_security import (
    TransportSecuritySettings
)

from . import store, commerce

from .models import (
    Cart,
    Preview,
    Order,
    MenuResult,
    SearchResult,
    Diet
)


# Verify authenticated MCP users
class Verifier:

    async def verify_token(self, token: str):

        uid = await asyncio.to_thread(
            store.token_user,
            token
        )

        if not uid:
            return None

        return AccessToken(
            token=token,
            client_id=uid,
            subject=uid,
            scopes=["commerce"]
        )


PUBLIC_URL = os.getenv(
    "PUBLIC_URL",
    "http://localhost:8000"
).rstrip("/")


# Initialize MCP server
mcp = FastMCP(

    "Twiggy Genie",

    instructions=(
        "Find safe dishes and respect customer preferences. "
        "Never violate dietary or allergen restrictions. "
        "Show the cart preview and wait for explicit user approval. "
        "Never place orders without a valid confirmation ID."
    ),

    streamable_http_path="/mcp",

    stateless_http=True,

    json_response=True,

    token_verifier=Verifier(),

    auth=AuthSettings(
        issuer_url=PUBLIC_URL,
        resource_server_url=None,
        required_scopes=["commerce"]
    ),

    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=[
            "localhost",
            "localhost:*",
            "127.0.0.1",
            "127.0.0.1:*",
            "twiggy-genie-9s6c.onrender.com",
        "twiggy-genie-9s6c.onrender.com:*"
        ],
        allowed_origins=[
            "http://localhost:*",
            "http://127.0.0.1:*",
            "https://twiggy-genie-9s6c.onrender.com"
        ]
    )
)


# Retrieve authenticated user's ID
def uid():

    token = get_access_token()

    if not token:

        raise ValueError("Unauthorized")

    return token.client_id


# Typed input constraints
Positive = Annotated[int, Field(ge=1)]

Spice = Annotated[int, Field(ge=1, le=5)]

Rating = Annotated[float, Field(ge=0, le=5)]

Limit = Annotated[int, Field(ge=1, le=50)]

@mcp.tool()
def search_restaurants(
    query: str | None = None,
    cuisine: str | None = None,
    city: str | None = None,
    diet: Diet | None = None,
    veg_only: bool = False,
    max_price: Positive | None = None,
    min_rating: Rating | None = None,
    max_eta_minutes: Positive | None = None,
    exclude_allergens: list[str] | None = None,
    min_spice: Spice | None = None,
    max_spice: Spice | None = None,
    limit: Limit = 20

) -> SearchResult:

    """Find open restaurants and safe dishes matching
    the user's location, diet, allergens, price,
    rating, spice and delivery time preferences."""

    return commerce.search(
        uid(),
        query=query,
        cuisine=cuisine,
        city=city,
        diet=diet,
        veg_only=veg_only,
        max_price=max_price,
        min_rating=min_rating,
        max_eta_minutes=max_eta_minutes,
        exclude_allergens=exclude_allergens or [],
        min_spice=min_spice,
        max_spice=max_spice,
        limit=limit
    )

@mcp.tool()
def get_menu(
    restaurant_id: str,
    query: str | None = None,
    diet: Diet | None = None,
    veg_only: bool = False,
    max_price: Positive | None = None,
    min_rating: Rating | None = None,
    max_eta_minutes: Positive | None = None,
    exclude_allergens: list[str] | None = None,
    min_spice: Spice | None = None,
    max_spice: Spice | None = None

) -> MenuResult:

    """Retrieve eligible menu items from a restaurant.
    Always respect customer dietary and allergen
    restrictions."""

    return commerce.menu(
        uid(),
        restaurant_id,
        query=query,
        diet=diet,
        veg_only=veg_only,
        max_price=max_price,
        min_rating=min_rating,
        max_eta_minutes=max_eta_minutes,
        exclude_allergens=exclude_allergens or [],
        min_spice=min_spice,
        max_spice=max_spice
    )

@mcp.tool()
def add_to_cart(
    dish_id: str,
    quantity: Annotated[
        int, Field(ge=0, le=99)
    ] = 1,

    operation: Literal[
        "add", "set", "remove", "swap"
    ] = "add",

    max_total: Positive | None = None,

    max_eta_minutes: Positive | None = None,

    allow_budget_override: bool = False,

    diet: Diet | None = None,

    exclude_allergens: list[str] | None = None,

    replace_dish_id: str | None = None,

    expected_cart_version: int | None = None

) -> Cart:

    """
    Add, update, remove or swap cart items.

    For swap, replace_dish_id identifies the old dish.
    The entire original quantity is transferred.

    Always enforce dietary restrictions, allergies
    and spending limits.

    Never override the budget without user approval.
    """

    return commerce.change_cart(
        uid=uid(),
        dish_id=dish_id,
        quantity=quantity,
        operation=operation,
        max_total=max_total,
        max_eta_minutes=max_eta_minutes,
        allow_budget_override=allow_budget_override,
        diet=diet,
        exclude_allergens=exclude_allergens or [],
        replace_dish_id=replace_dish_id,
        expected_cart_version=expected_cart_version
    )

@mcp.tool()
def view_cart() -> Cart:

    """Retrieve the current authenticated user's cart,
    including items, quantities, total and delivery ETA."""

    return commerce.view_cart(uid())

@mcp.tool()
def preview_order() -> Preview:

    """Generate a five-minute, single-use confirmation ID.
    Show the complete order preview to the user
    and wait for explicit approval."""

    return commerce.preview(uid())

@mcp.tool()
def place_order(
    confirmation_id: str,
    confirm_high_total: bool = False,
    confirm_budget_override: bool = False

) -> Order:

    """Place an order only after explicit user approval
    using a valid confirmation ID from preview_order.
    Additional confirmation is required above Rs. 2000
    or when overriding the user's default budget."""

    return commerce.place(
        uid(),
        confirmation_id,
        confirm_high_total,
        confirm_budget_override
    )

@mcp.tool()
def track_order(order_id: str) -> Order:

    """Retrieve the delivery status of an order
    belonging to the authenticated user."""

    return commerce.track(
        uid(),
        order_id
    )

@mcp.tool()
def cancel_order(order_id: str) -> Order:

    """Cancel an order belonging to this user,
    provided preparation has not started."""

    return commerce.cancel(
        uid(),
        order_id
    )

@mcp.tool()
def get_order_history() -> list[Order]:

    """Retrieve the authenticated user's past orders
    for personalized recommendations and reordering."""

    return commerce.history(uid())