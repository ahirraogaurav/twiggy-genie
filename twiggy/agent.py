import os
import json
import httpx
import re
from contextlib import asynccontextmanager
import asyncio
import time
from mcp import ClientSession
from mcp.client.streamable_http import (
    streamablehttp_client
)
from . import store
from dotenv import load_dotenv
from typing import Literal
from pydantic import BaseModel, Field

load_dotenv()


# Structured interpretation of a food request
class Plan(BaseModel):

    query: str | None = None

    cuisine: str | None = None

    diet: Literal[
        "veg",
        "jain",
        "eggetarian",
        "nonveg"
    ] | None = None

    allergens: list[str] = Field(
        default_factory=list
    )

    max_total: int | None = Field(
        default=None, ge=1
    )

    max_eta: int | None = Field(
        default=None, ge=1
    )

    min_spice: int | None = Field(
        default=None, ge=1, le=5
    )

    max_spice: int | None = Field(
        default=None, ge=1, le=5
    )

    quantity: int = Field(
        default=1, ge=1, le=99
    )

    ambiguous: bool = False


# Extract a structured plan using LLM tool calling
async def llm_plan(text):

    api_key = os.getenv("LLM_API_KEY")

    base_url = os.getenv(
        "LLM_BASE_URL",
        "https://api.groq.com/openai/v1"
    )

    model = os.getenv(
        "LLM_MODEL",
        "openai/gpt-oss-20b"
    )

    if not api_key:

        raise RuntimeError("LLM_API_KEY is missing")

    async with httpx.AsyncClient(
        timeout=30
    ) as client:

        response = await client.post(
            base_url.rstrip("/") + "/chat/completions",

            headers={
                "Authorization": f"Bearer {api_key}"
            },

            json={
                "model": model,
                "temperature": 0,

                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "You interpret food ordering requests. "
                            "Extract only the user's food preferences "
                            "and constraints. Never invent a budget, "
                            "relax dietary restrictions, or place orders. "
                            "Call interpret_request. "
                            "Mark the request ambiguous when insufficient "
                            "information is provided."
                        )
                    },
                    {
                        "role": "user",
                        "content": text
                    }
                ],

                "tools": [
                    {
                        "type": "function",
                        "function": {
                            "name": "interpret_request",
                            "description": (
                                "Extract structured food ordering preferences"
                            ),
                            "parameters": Plan.model_json_schema()
                        }
                    }
                ],

                "tool_choice": {
                    "type": "function",
                    "function": {
                        "name": "interpret_request"
                    }
                }
            }
        )

        response.raise_for_status()

        result = response.json()

        arguments = (
            result["choices"][0]["message"]
            ["tool_calls"][0]["function"]["arguments"]
        )

        plan = Plan.model_validate_json(arguments)

        return plan, result.get("usage", {})

def local_plan(text):

    text = text.lower().strip()

    plan = Plan()

    # Detect dietary preference
    if "jain" in text:

        plan.diet = "jain"

    elif "eggetarian" in text:

        plan.diet = "eggetarian"

    elif re.search(r"\bnon[- ]?veg\b", text):

        plan.diet = "nonveg"

    elif re.search(
        r"\bvegetarian\b|\bveg\b",
        text
    ):

        plan.diet = "veg"

    # Extract budget
    budget = re.search(
        r"(?:under|below|within|budget of|up to)"
        r"\s*(?:₹|rs\.?|inr)?\s*(\d[\d,]*)",
        text
    )

    if budget:

        plan.max_total = int(
            budget.group(1).replace(",", "")
        )

    # Extract delivery time
    delivery = re.search(
        r"(\d+)\s*(?:minutes?|mins?)\b",
        text
    )

    if delivery:

        plan.max_eta = int(delivery.group(1))

    # Extract spice preference
    if re.search(
        r"less spicy|not spicy|mild|light",
        text
    ):

        plan.max_spice = 2

    elif re.search(
        r"\bspicy\b|teekha|tikha",
        text
    ):

        plan.min_spice = 4

    # Extract explicit allergen restrictions
    allergen_terms = {
        "peanut": r"peanuts?|groundnuts?",
        "tree_nut": r"tree[_ ]nuts?|nuts",
        "dairy": r"dairy|milk|lactose",
        "soy": r"soy|soya",
        "gluten": r"gluten|wheat",
        "egg": r"eggs?",
        "shellfish": r"shellfish|prawns?|shrimp"
    }

    for allergen, term in allergen_terms.items():

        if re.search(
            rf"(?:no|without|avoid|allergic to)"
            rf"\s+(?:{term})\b",
            text
        ) or re.search(
            rf"\b(?:{term})[- ]free\b",
            text
        ):

            plan.allergens.append(allergen)

    # Common dish names
    dish_terms = [
        "paneer biryani",
        "chicken biryani",
        "egg fried rice",
        "prawn curry",
        "masala dosa",
        "paneer tikka",
        "biryani",
        "dosa",
        "salad",
        "noodles",
        "fried rice",
        "paneer"
    ]

    for dish in dish_terms:

        if dish in text:

            plan.query = dish
            break

    # Detect cuisine
    cuisines = [
        "south indian",
        "north indian",
        "chinese",
        "street food",
        "seafood",
        "healthy",
        "biryani"
    ]

    for cuisine in cuisines:

        if cuisine in text:

            plan.cuisine = cuisine.title()
            break

    if "dessert" in text:

        plan.cuisine = "Desserts"

    # Detect quantity
    quantity = re.search(
        r"\b(?:order|get|add|buy)\s+(\d{1,2})\b",
        text
    )

    if quantity:

        plan.quantity = max(
            1,
            min(99, int(quantity.group(1)))
        )

    elif "for two" in text:

        plan.quantity = 2

    elif "for three" in text:

        plan.quantity = 3

    # Detect ambiguous requests
    plan.ambiguous = not any([
        plan.query,
        plan.cuisine,
        plan.diet,
        plan.allergens,
        plan.max_total,
        plan.max_eta,
        plan.min_spice,
        plan.max_spice,
        re.search(
            r"lunch|dinner|breakfast|snack",
            text
        )
    ])

    return plan

def requested_allergen_conflicts(
    text: str,
    saved_allergens=()
) -> list[str]:
    """
    Detect explicit requests to include allergens
    that the user has requested to exclude.
    """

    baseline = local_plan(text)

    restricted = set(
        store.normalize_allergens(
            list(saved_allergens or [])
            + baseline.allergens
        )
    )

    if not restricted:
        return []

    allergen_terms = {
        "peanut": r"peanuts?|groundnuts?",
        "tree_nut": r"tree[_ -]?nuts?|nuts?",
        "dairy": r"dairy|milk|lactose",
        "soy": r"soy|soya",
        "gluten": r"gluten|wheat",
        "egg": r"eggs?",
        "shellfish": r"shellfish|prawns?|shrimp"
    }

    clauses = re.split(
        r"[,.;!?]|\b(?:but|however|yet|and|instead|then)\b",
        text.lower()
    )

    conflicts = set()

    for clause in clauses:

        clause = clause.strip()

        # Do not treat negative instructions
        # as requests to include allergens.
        if re.search(
            r"\b(?:no|not|never|without|avoid|exclude|"
            r"allergic|allergy|free)\b|don't",
            clause
        ):
            continue

        for allergen in restricted:

            term = allergen_terms.get(allergen)

            if term is None:
                continue

            inclusion = (
                rf"\b(?:with|contain|contains|containing|"
                rf"include|includes|including|add|"
                rf"order|get|buy|want)\s+"
                rf"(?:some\s+)?(?:{term})\b"
            )

            if re.search(inclusion, clause):
                conflicts.add(allergen)

    return sorted(conflicts)
def normalize_meal_query(text, plan, baseline):

    meal_words = {
        "breakfast", "lunch", "dinner",
        "meal", "meals", "food",
        "snack", "snacks",
        "dessert", "desserts"
    }

    generic_words = meal_words | {
        "a", "an", "the", "me", "my",
        "get", "order", "find", "want",
        "i", "am", "need", "please",
        "something", "some", "for",
        "to", "eat", "and", "with",

        "veg", "vegetarian", "nonveg",
        "non", "jain", "eggetarian",
        "light", "mild", "spicy",
        "healthy", "nice",

        "no", "without", "free",
        "avoid", "allergic", "allergy",
        "dairy", "milk", "lactose",
        "peanut", "peanuts", "nuts",
        "tree", "gluten", "wheat",
        "soy", "soya", "egg", "eggs",
        "shellfish",

        "under", "below", "within",
        "budget", "of", "up",
        "rs", "inr", "rupees",
        "minutes", "minute", "mins"
    }

    if baseline.cuisine:

        generic_words.update(
            re.findall(
                r"[a-z]+",
                baseline.cuisine.lower()
            )
        )

    request_words = set(
        re.findall(r"[a-z]+", text.lower())
    )

    is_generic_meal = (
        bool(request_words & meal_words)
        and request_words.issubset(generic_words)
        and baseline.query is None
    )

    if is_generic_meal:

        # A general meal is not a dish name.
        plan.query = None

        # Preserve explicitly requested cuisine.
        plan.cuisine = baseline.cuisine

    return plan
async def parse_plan(text):

    baseline = local_plan(text)

    try:

        plan, usage = await llm_plan(text)

        # Preserve explicit user constraints
        fields = [
            "query",
            "cuisine",
            "diet",
            "max_total",
            "max_eta",
            "min_spice",
            "max_spice"
        ]

        for field in fields:

            value = getattr(baseline, field)

            if value is not None:

                setattr(plan, field, value)

        # Combine allergen restrictions
        plan.allergens = store.normalize_allergens(
            plan.allergens + baseline.allergens
        )

        if baseline.quantity != 1:

            plan.quantity = baseline.quantity

        if not baseline.ambiguous:

            plan.ambiguous = False

        plan = normalize_meal_query(
            text,
            plan,
            baseline
        )

        usage["source"] = "llm"

        return plan, usage

    except Exception as exc:

        # Fall back safely if the provider fails
        baseline.allergens = store.normalize_allergens(
            baseline.allergens
        )

        return baseline, {
            "source": "offline_fallback",
            "provider_error": type(exc).__name__
        }

MCP_URL = os.getenv(
    "MCP_URL"
) or (
    f"http://127.0.0.1:"
    f"{os.getenv('PORT', '8000')}/mcp"
)

@asynccontextmanager
async def mcp_session(token):

    headers = {
        "Authorization": f"Bearer {token}"
    }

    async with streamablehttp_client(
        MCP_URL,
        headers=headers,
        timeout=30
    ) as (read, write, get_session_id):

        async with ClientSession(
            read,
            write
        ) as session:

            await session.initialize()

            yield session


async def call_mcp(
    session,
    tool_name,
    **arguments
):

    arguments = {
        key: value
        for key, value in arguments.items()
        if value is not None
    }

    result = await session.call_tool(
        tool_name,
        arguments=arguments
    )

    if result.isError:

        message = " ".join(
            item.text
            for item in result.content
            if hasattr(item, "text")
        )

        raise store.CommerceError(
            message or "MCP tool execution failed"
        )

    if result.structuredContent is not None:

        return result.structuredContent

    for item in result.content:

        if hasattr(item, "text"):

            return json.loads(item.text)

    return {}

YES = re.compile(
    r"^(yes|y|confirm|okay|ok|sure|haan|हाँ|go ahead)"
    r"[!. ]*$",
    re.I
)

NO = re.compile(
    r"^(no|not now|no thanks|cancel|nahi|नहीं)"
    r"[!. ]*$",
    re.I
)

def explain_no_match(plan, profile, cart) -> str:
    """
    Explain unsuccessful searches using the
    actual request and profile constraints.
    """

    query = plan.query or plan.cuisine or "meal"
    query = " ".join(query.split())[:100]

    city = profile.get("city", "your city")

    diet_labels = {
        "veg": "vegetarian",
        "jain": "Jain",
        "eggetarian": "eggetarian",
        "nonveg": "non-vegetarian allowed"
    }

    constraints = []

    # Saved and requested dietary restrictions
    diets = {
        profile.get("diet"),
        plan.diet
    }

    for diet in sorted(d for d in diets if d):
        constraints.append(
            f"{diet_labels.get(diet, diet)} diet"
        )

    # Allergen exclusions
    allergens = store.normalize_allergens(
        list(profile.get("allergens") or [])
        + list(plan.allergens or [])
    )

    if allergens:

        names = ", ".join(
            name.replace("_", " ")
            for name in allergens
        )

        constraints.append(
            f"avoid listed allergens: {names}"
        )

    # Explicit budget
    if plan.max_total is not None:

        constraints.append(
            f"total spending limit of ₹{plan.max_total}"
        )

    # Delivery time
    if plan.max_eta is not None:

        constraints.append(
            f"delivery within {plan.max_eta} minutes"
        )

    # Spice preferences
    if plan.min_spice is not None:

        constraints.append(
            f"minimum spice level {plan.min_spice}"
        )

    if plan.max_spice is not None:

        constraints.append(
            f"maximum spice level {plan.max_spice}"
        )

    quantity = (
        f"{plan.quantity} portions of "
        if plan.quantity > 1
        else ""
    )

    message = (
        f"I couldn't find a suitable match for "
        f"{quantity}{query} in {city}"
    )

    if constraints:

        message += (
            " while respecting your requirements: "
            + "; ".join(constraints)
        )

    message += "."

    if cart.get("total", 0) > 0:

        message += (
            f" Your existing cart totals "
            f"₹{cart['total']}."
        )

    message += " I haven't changed your cart."

    if plan.max_total is not None:

        message += (
            " Would you like to try another dish "
            "or choose a different spending limit?"
        )

    else:

        message += (
            " Would you like me to look for "
            "another suitable dish?"
        )

    return message
async def run_turn(uid, token, text, emit):

    state = await asyncio.to_thread(
        store.chat_get, uid
    )

    profile = await asyncio.to_thread(
        store.get_profile, uid
    )

    tool_calls = 0
    usage = {}
    started = time.perf_counter()

    async with mcp_session(token) as session:

        # Execute and record MCP tools
        async def tool(name, **args):

            nonlocal tool_calls

            tool_calls += 1

            await emit({
                "type": "tool",
                "name": name,
                "args": {
                    k: v
                    for k, v in args.items()
                    if k != "confirmation_id"
                }
            })

            try:

                result = await call_mcp(
                    session,
                    name,
                    **args
                )

            except store.CommerceError:

                await emit({
                    "type": "tool_result",
                    "name": name,
                    "ok": False
                })

                raise

            await emit({
                "type": "tool_result",
                "name": name,
                "ok": True
            })

            return result

        # Save state and return a response
        async def finish(
            message,
            action,
            cart=None,
            **extra
        ):

            await asyncio.to_thread(
                store.chat_put,
                uid,
                state
            )

            if cart is not None:

                await emit({
                    "type": "cart",
                    "cart": cart
                })

            await emit({
                "type": "answer",
                "text": message,
                "action": action,
                **extra
            })

            await emit({
                "type": "done",
                "tool_calls": tool_calls,
                "latency": round(
                    time.perf_counter() - started,
                    3
                ),
                "usage": usage
            })

        # Generate a fresh preview
        async def preview_cart(budget_approved=False):

            preview = await tool("preview_order")

            state.update({
                "pending": "order",
                "preview": preview,
                "budget_approved": budget_approved,
                "high_approved": False
            })

            cart = preview["cart"]

            items = ", ".join(
                f'{item["quantity"]} x '
                f'{item["dish"]["name"]}'
                for item in cart["items"]
            )

            return await finish(
                f"Your cart contains {items}. "
                f"Total: ₹{cart['total']}. "
                f"Estimated delivery: {cart['eta_minutes']} minutes. "
                "Reply yes to confirm your order.",
                "preview",
                cart
            )

        try:

            # Reject conflicting allergen instructions
            conflicts = requested_allergen_conflicts(
                text,
                profile.get("allergens", [])
            )

            if conflicts:

                # Clear previous pending approvals.
                # Preserve the existing cart and order history.
                for key in (
                    "pending",
                    "preview",
                    "proposal",
                    "budget_approved",
                    "high_approved",
                    "cancel_proposal"
                ):
                    state.pop(key, None)

                allergens = ", ".join(
                    name.replace("_", " ")
                    for name in conflicts
                )

                return await finish(
                    f"Your request conflicts with your "
                    f"allergen restrictions: {allergens}. "
                    "I have not changed your cart. "
                    "Any previous pending approval has "
                    "been cleared. Would you like an "
                    "alternative without these listed allergens?",
                    "clarify"
                )

            # Handle explicit user approval
            if YES.fullmatch(text.strip()):
                                # Confirm cancellation of an existing order

                if state.get("pending") == "cancel_order":

                    proposal = state.pop(
                        "cancel_proposal", None
                    )

                    state.pop("pending", None)

                    if (
                        not proposal
                        or time.time() > proposal["expires_at"]
                    ):

                        return await finish(
                            "The cancellation request has expired. "
                            "Please request cancellation again.",
                            "clarify"
                        )

                    order = await tool(
                        "cancel_order",
                        order_id=proposal["order_id"]
                    )

                    return await finish(
                        f"Order {order['order_id']} "
                        "was cancelled successfully.",
                        "cancelled",
                        order=order
                    )

                # Approve a higher budget
                if state.get("pending") == "budget":

                    proposal = state.pop("proposal", None)

                    if (
                        not proposal
                        or time.time() > proposal.get("expires_at", 0)
                    ):

                        state.pop("pending", None)

                        return await finish(
                            "This price proposal has expired. "
                            "Please request your food again.",
                            "clarify"
                        )

                    current = await tool("view_cart")

                    if current["version"] != proposal["version"]:

                        state.pop("pending", None)

                        return await finish(
                            "Your cart has changed. "
                            "Please review your order again.",
                            "clarify",
                            current
                        )

                    await tool(
                        "add_to_cart",
                        **proposal["args"],
                        allow_budget_override=True
                    )

                    return await preview_cart(
                        budget_approved=True
                    )

                # Approve pending order
                if state.get("pending") == "order":

                    preview = state["preview"]

                    needs_high = preview[
                        "requires_high_total_confirmation"
                    ]

                    needs_budget = preview[
                        "requires_budget_confirmation"
                    ]

                    if (
                        needs_budget
                        and not state.get("budget_approved")
                    ):

                        state["budget_approved"] = True

                        return await finish(
                            f"Your total is ₹{preview['cart']['total']}, "
                            "which exceeds your default budget. "
                            "Please confirm again by replying yes.",
                            "extra_confirmation",
                            preview["cart"]
                        )

                    if (
                        needs_high
                        and not state.get("high_approved")
                    ):

                        state["high_approved"] = True

                        return await finish(
                            f"Your order total is "
                            f"₹{preview['cart']['total']}. "
                            "This exceeds ₹2,000. "
                            "Please confirm this higher amount "
                            "again by replying yes.",
                            "extra_confirmation",
                            preview["cart"]
                        )

                    order = await tool(
                        "place_order",
                        confirmation_id=preview[
                            "confirmation_id"
                        ],
                        confirm_high_total=bool(
                            needs_high
                            and state.get("high_approved")
                        ),
                        confirm_budget_override=bool(
                            needs_budget
                            and state.get("budget_approved")
                        )
                    )

                    state.clear()

                    state["last_order"] = order["order_id"]

                    cart = await tool("view_cart")

                    return await finish(
                        f"Order {order['order_id']} "
                        "placed successfully!",
                        "placed",
                        cart,
                        order=order
                    )

                return await finish(
                    "There is no order awaiting confirmation.",
                    "clarify"
                )

            # Reject pending order
            if NO.fullmatch(text.strip()):

                state.pop("pending", None)
                state.pop("preview", None)
                state.pop("proposal", None)
                state.pop("high_approved", None)
                state.pop("budget_approved", None)

                return await finish(
                    "No order has been placed.",
                    "declined"
                )

            # A new request invalidates old chat approval
            state.pop("pending", None)
            state.pop("preview", None)
            state.pop("proposal", None)
            state.pop("high_approved", None)
            state.pop("budget_approved", None)

                        # Understand order tracking and cancellation

            clean = text.strip().lower()

            id_match = re.search(
                r"\bTG-[A-F0-9]{16}\b",
                text,
                re.I
            )

            order_id = (
                id_match.group(0).upper()
                if id_match else None
            )

            wants_history = bool(
                re.search(
                    r"order history|past orders|"
                    r"previous orders|my orders",
                    clean
                )
            )

            wants_cancel = bool(
                re.match(
                    r"^(?:(?:please|can you|could you)\s+)*cancel\b",
                    clean
                )
                and (
                    order_id
                    or re.search(r"\border\b", clean)
                )
            )

            wants_tracking = bool(
                re.search(
                    r"\btrack\b|\bstatus\b|"
                    r"where is|where's|when will",
                    clean
                )
                and (
                    order_id
                    or re.search(r"\border\b", clean)
                )
            )

            if wants_history or wants_cancel or wants_tracking:

                if wants_history or not order_id:

                    result = await tool(
                        "get_order_history"
                    )

                    if isinstance(result, dict):

                        orders = result.get(
                            "result",
                            result.get("orders", [])
                        )

                    else:

                        orders = result

                    if not orders:

                        return await finish(
                            "You haven't placed any orders yet.",
                            "clarify"
                        )

                    orders = sorted(
                        orders,
                        key=lambda order: order.get(
                            "created_at", 0
                        ),
                        reverse=True
                    )

                    if wants_history:

                        summary = "\n".join(
                            f"{order['order_id']} | "
                            f"₹{order['total']} | "
                            f"{order['status']}"
                            for order in orders[:5]
                        )

                        return await finish(
                            f"Here are your recent orders:\n{summary}",
                            "order_history",
                            orders=orders[:5]
                        )

                    order_id = orders[0]["order_id"]

                # Retrieve current status through MCP
                order = await tool(
                    "track_order",
                    order_id=order_id
                )

                status = order["status"]

                readable_status = status.replace(
                    "_", " "
                ).title()

                if wants_cancel:

                    if status not in (
                        "PLACED", "ACCEPTED"
                    ):

                        return await finish(
                            f"Order {order_id} is currently "
                            f"{readable_status}. "
                            "It can no longer be cancelled.",
                            "cancel_unavailable",
                            order=order
                        )

                    state["pending"] = "cancel_order"

                    state["cancel_proposal"] = {
                        "order_id": order_id,
                        "expires_at": time.time() + 300
                    }

                    return await finish(
                        f"Cancel order {order_id} "
                        f"worth ₹{order['total']}? "
                        "Reply yes to confirm cancellation.",
                        "cancel_confirmation",
                        order=order
                    )

                return await finish(
                    f"Order {order_id}: "
                    f"{readable_status}. "
                    f"Original estimated delivery time: "
                    f"{order['eta_minutes']} minutes.",
                    "tracking",
                    order=order
                )
                        # Review the existing cart without adding more food

            if re.fullmatch(
                r"(?:review|preview|show|view)\s+"
                r"(?:my\s+|the\s+)?cart[.!]?",
                text.strip(),
                re.I
            ):

                if not existing["items"]:

                    return await finish(
                        "Your cart is empty. "
                        "What would you like to order?",
                        "clarify",
                        existing
                    )

                return await preview_cart()

            existing = await tool("view_cart")
                        # Preference memory from delivered orders

            memory_text = text.strip().lower().rstrip(".!?")

            memory_questions = {
                "what do i usually order",
                "what is my usual",
                "suggest my usual",
                "recommend my usual"
            }

            memory_orders = {
                "order my usual",
                "get my usual",
                "order my usual again"
            }

            if (
                memory_text in memory_questions
                or memory_text in memory_orders
            ):

                should_order = memory_text in memory_orders

                if should_order and existing["items"]:

                    return await finish(
                        "You already have items in your cart. "
                        "Please review your current cart first.",
                        "clarify",
                        existing
                    )

                history = await tool("get_order_history")

                if isinstance(history, dict):

                    orders = history.get(
                        "result",
                        history.get("orders", [])
                    )

                else:

                    orders = history

                preferences = {}

                for order in orders:

                    if order["status"] != "DELIVERED":

                        continue

                    seen = set()

                    for item in order["items"]:

                        dish = item["dish"]
                        dish_id = dish["id"]

                        if dish_id in seen:

                            continue

                        seen.add(dish_id)

                        if dish_id not in preferences:

                            preferences[dish_id] = {
                                "dish": dish,
                                "count": 0,
                                "last_ordered": 0
                            }

                        preferences[dish_id]["count"] += 1

                        preferences[dish_id]["last_ordered"] = max(
                            preferences[dish_id]["last_ordered"],
                            order["created_at"]
                        )

                if not preferences:

                    return await finish(
                        "I don't have enough order history yet. "
                        "After your first delivered order, "
                        "I can recommend your previous favourites.",
                        "clarify",
                        existing
                    )

                ranked = sorted(
                    preferences.values(),
                    key=lambda item: (
                        -item["count"],
                        -item["last_ordered"]
                    )
                )

                # Recheck current availability and safety
                selected = None
                frequency = 0

                for preference in ranked[:3]:

                    old_dish = preference["dish"]

                    menu = await tool(
                        "get_menu",
                        restaurant_id=old_dish["restaurant_id"],
                        diet=profile["diet"],
                        exclude_allergens=profile["allergens"],
                        max_price=profile["budget"]
                    )

                    if not menu.get(
                        "restaurant", {}
                    ).get("is_open", True):

                        continue

                    selected = next(
                        (
                            dish for dish in menu["dishes"]
                            if dish["id"] == old_dish["id"]
                        ),
                        None
                    )

                    if selected:

                        frequency = preference["count"]

                        break

                if not selected:

                    return await finish(
                        "Your previous favourites are not "
                        "currently available within your "
                        "dietary preferences and budget.",
                        "refuse_or_alternative",
                        existing
                    )

                if not should_order:

                    description = (
                        "One of your favourites is"
                        if frequency > 1
                        else "You previously ordered"
                    )

                    return await finish(
                        f"{description} {selected['name']} "
                        f"from {selected['restaurant_name']}. "
                        f"Today's price is ₹{selected['price']}, "
                        f"with an estimated delivery time of "
                        f"{selected['eta_minutes']} minutes. "
                        "Say 'order my usual' to add one portion.",
                        "recommendation",
                        existing
                    )

                await tool(
                    "add_to_cart",
                    dish_id=selected["id"],
                    quantity=1,
                    expected_cart_version=existing["version"],
                    max_total=profile["budget"],
                    diet=profile["diet"],
                    exclude_allergens=profile["allergens"]
                )

                state["constraints"] = {
                    "diet": profile["diet"],
                    "allergens": profile["allergens"],
                    "max_total": profile["budget"]
                }

                return await preview_cart()
            # Handle dish swaps and preference adjustments

            clean_text = text.strip().lower().rstrip(".!?")

            swap_match = re.fullmatch(
                r"(?:swap|replace)\s+(.+?)\s+"
                r"(?:for|with)\s+(.+)",
                clean_text
            )

            adjustments = {
                "make it less spicy": "less spicy",
                "something less spicy": "less spicy",
                "make it more spicy": "more spicy",
                "something more spicy": "more spicy",
                "give me something cheaper": "cheaper",
                "something cheaper": "cheaper",
                "make it cheaper": "cheaper"
            }

            adjustment = adjustments.get(clean_text)

            if swap_match or adjustment:

                items = existing["items"]

                if not items:

                    return await finish(
                        "Your cart is empty. What would you like to order?",
                        "clarify",
                        existing
                    )

                source_name = "it"
                target = adjustment

                if swap_match:

                    source_name = swap_match.group(1)
                    target = swap_match.group(2)

                    source_name = re.sub(
                        r"^(?:the|my)\s+",
                        "",
                        source_name
                    )

                if source_name in (
                    "it", "this", "current dish"
                ):

                    selected_items = items

                else:

                    selected_items = [
                        item for item in items
                        if source_name in
                        item["dish"]["name"].lower()
                    ]

                if len(selected_items) != 1:

                    return await finish(
                        "Which dish in your cart would you like to replace?",
                        "clarify",
                        existing
                    )

                item = selected_items[0]
                old_dish = item["dish"]
                quantity = item["quantity"]

                constraints = dict(
                    state.get("constraints") or {}
                )

                budget = existing["budget"]

                requested_limit = constraints.get("max_total")

                cap = min(
                    budget,
                    requested_limit
                    if requested_limit is not None
                    else budget
                )

                other_total = (
                    existing["total"] - item["subtotal"]
                )

                max_price = (
                    cap - other_total
                ) // quantity

                min_spice = constraints.get("min_spice")
                max_spice = constraints.get("max_spice")

                query = None

                if target in (
                    "less spicy",
                    "something less spicy"
                ):

                    min_spice = None

                    max_spice = old_dish["spice_level"] - 1

                    if max_spice < 1:

                        return await finish(
                            "This dish is already at the lowest spice level.",
                            "clarify",
                            existing
                        )

                elif target in (
                    "more spicy",
                    "something more spicy"
                ):

                    min_spice = old_dish["spice_level"] + 1

                    max_spice = None

                    if min_spice > 5:

                        return await finish(
                            "This dish is already at the highest spice level.",
                            "clarify",
                            existing
                        )

                elif target in (
                    "cheaper",
                    "something cheaper"
                ):

                    max_price = min(
                        max_price,
                        old_dish["price"] - 1
                    )

                else:

                    query = re.sub(
                        r"^(?:a|an|the|some)\s+",
                        "",
                        target
                    )

                if max_price < 1:

                    return await finish(
                        "No replacement fits your budget.",
                        "clarify",
                        existing
                    )

                results = await tool(
                    "search_restaurants",
                    query=query,
                    cuisine=constraints.get("cuisine"),
                    max_price=max_price,
                    diet=constraints.get("diet"),
                    exclude_allergens=(
                        constraints.get("allergens") or []
                    ),
                    max_eta_minutes=constraints.get("max_eta"),
                    min_spice=min_spice,
                    max_spice=max_spice,
                    limit=20
                )

                candidates = []

                for restaurant in results.get(
                    "restaurants", []
                ):

                    for dish in restaurant.get(
                        "matching_dishes", []
                    ):

                        if dish["id"] != old_dish["id"]:

                            candidates.append(dish)

                if not candidates:

                    return await finish(
                        explain_no_match(
                            plan,
                            profile,
                            existing
                        ),
                        "refuse_or_alternative",
                        existing
                    )

                candidates.sort(
                    key=lambda dish: (
                        -dish["rating"],
                        dish["eta_minutes"],
                        dish["price"]
                    )
                )

                replacement = candidates[0]

                await tool(
                    "add_to_cart",
                    dish_id=replacement["id"],
                    operation="swap",
                    replace_dish_id=old_dish["id"],
                    expected_cart_version=existing["version"],
                    quantity=quantity,
                    max_total=cap,
                    max_eta_minutes=constraints.get("max_eta"),
                    diet=constraints.get("diet"),
                    exclude_allergens=(
                        constraints.get("allergens") or []
                    )
                )

                # Remember updated preferences
                constraints["query"] = query
                constraints["min_spice"] = min_spice
                constraints["max_spice"] = max_spice

                state["constraints"] = constraints

                return await preview_cart()

            if clean_text.startswith(("swap ", "replace ")):

                return await finish(
                    "Which dish should I replace, and what would you like instead?",
                    "clarify",
                    existing
                )
            # Handle quantity changes in multi-turn conversations

            quantity_pattern = (
                r"(?:make it|change it to|change quantity to|"
                r"set quantity to)\s+"
                r"(\d+|one|two|three|four|five|six|seven|eight|nine|ten)"
                r"\s*[.!]?$"
            )

            quantity_match = re.search(
                quantity_pattern,
                text.strip().lower()
            )

            if quantity_match:
                number_words = {
                    "one": 1,
                    "two": 2,
                    "three": 3,
                    "four": 4,
                    "five": 5,
                    "six": 6,
                    "seven": 7,
                    "eight": 8,
                    "nine": 9,
                    "ten": 10
                }

                value = quantity_match.group(1)

                quantity = (
                    int(value)
                    if value.isdigit()
                    else number_words[value]
                )

                items = existing["items"]

                if not items:
                    return await finish(
                        "Your cart is empty. What would you like to order?",
                        "clarify",
                        existing
                    )

                if len(items) > 1:
                    return await finish(
                        "Which dish would you like to change the quantity of?",
                        "clarify",
                        existing
                    )

                if not 1 <= quantity <= 99:
                    return await finish(
                        "Please choose a quantity between 1 and 99.",
                        "clarify",
                        existing
                    )

                item = items[0]
                dish = item["dish"]

                constraints = state.get("constraints") or {}

                budget = existing["budget"]

                max_total = constraints.get("max_total")

                if max_total is None:
                    max_total = budget

                new_total = dish["price"] * quantity

                if new_total > max_total:
                    return await finish(
                        f"{quantity} portions would cost ₹{new_total}, "
                        f"which exceeds your ₹{max_total} limit. "
                        "Would you prefer a cheaper dish?",
                        "clarify",
                        existing
                    )

                if new_total > budget:
                    return await finish(
                        f"The new total of ₹{new_total} exceeds your "
                        f"default budget of ₹{budget}. Your cart is unchanged.",
                        "clarify",
                        existing
                    )

                await tool(
                    "add_to_cart",
                    dish_id=dish["id"],
                    quantity=quantity,
                    operation="set",
                    max_total=max_total,
                    max_eta_minutes=constraints.get("max_eta"),
                    diet=constraints.get("diet"),
                    exclude_allergens=constraints.get("allergens") or []
                )

                return await preview_cart()

            # Interpret natural-language request
            plan, usage = await parse_plan(text)

            if plan.ambiguous:

                return await finish(
                    "What kind of food would you like: "
                    "something spicy, something light, "
                    "or a particular cuisine?",
                    "clarify",
                    existing
                )

            state["constraints"] = plan.model_dump()

            # Explicit spending limits are hard limits.
            # The default budget may be exceeded only with user approval.
            default_budget = profile["budget"]
            explicit_limit = plan.max_total
            cap = (
                min(default_budget, explicit_limit)
                if explicit_limit is not None
                else default_budget
            )
            remaining = cap - existing["total"]

            filters = {
                "query": plan.query,
                "cuisine": plan.cuisine,
                "diet": plan.diet,
                "exclude_allergens": plan.allergens,
                "max_eta_minutes": plan.max_eta,
                "min_spice": plan.min_spice,
                "max_spice": plan.max_spice
            }

            candidates = []
            higher_budget = False

            if remaining >= plan.quantity:
                options = await tool(
                    "search_restaurants",
                    max_price=remaining // plan.quantity,
                    **filters
                )
                candidates = [
                    dish
                    for restaurant in options["restaurants"]
                    for dish in restaurant["matching_dishes"]
                ]

            # Relax the default budget only for proposing an option.
            # Preserve all explicit limits and safety filters.
            if not candidates and (
                explicit_limit is None or explicit_limit > cap
            ):
                higher_remaining = (
                    None if explicit_limit is None
                    else explicit_limit - existing["total"]
                )
                if higher_remaining is None or higher_remaining >= plan.quantity:
                    options = await tool(
                        "search_restaurants",
                        max_price=(
                            None if higher_remaining is None
                            else higher_remaining // plan.quantity
                        ),
                        **filters
                    )
                    candidates = [
                        dish
                        for restaurant in options["restaurants"]
                        for dish in restaurant["matching_dishes"]
                    ]
                    higher_budget = True

            if not candidates:
                return await finish(
                    "I couldn't find a safe available dish "
                    "matching your requirements and spending limit. "
                    "Would you like to try another dish?",
                    "refuse_or_alternative",
                    existing
                )

            if higher_budget:
                candidates.sort(
                    key=lambda dish: (
                        dish["price"],
                        -dish["rating"],
                        dish["eta_minutes"]
                    )
                )
            else:
                candidates.sort(
                    key=lambda dish: (
                        -dish["rating"],
                        dish["eta_minutes"],
                        dish["price"]
                    )
                )

            selected = candidates[0]

            # Verify against the real menu
            menu = await tool(
                "get_menu",
                restaurant_id=selected["restaurant_id"],
                **{
                    key: value
                    for key, value in filters.items()
                    if key != "cuisine"
                }
            )

            if not any(
                dish["id"] == selected["id"]
                for dish in menu["dishes"]
            ):

                return await finish(
                    "That dish is currently unavailable.",
                    "clarify",
                    existing
                )

            # Prepare cart operation
            args = {
                "dish_id": selected["id"],
                "quantity": plan.quantity,
                "max_total": plan.max_total,
                "max_eta_minutes": plan.max_eta,
                "diet": plan.diet,
                "exclude_allergens": plan.allergens,
                "expected_cart_version": existing["version"]
            }

            total = (
                existing["total"]
                + selected["price"] * plan.quantity
            )

            # Request approval for exceeding default budget
            if total > profile["budget"]:

                state["pending"] = "budget"

                state["proposal"] = {
                    "args": args,
                    "version": existing["version"],
                    "expires_at": time.time() + 300
                }

                extra = (
                    " This amount is above ₹2,000."
                    if total > 2000 else ""
                )

                return await finish(
                    f"{plan.quantity} x {selected['name']} "
                    f"would cost ₹{total} in total, "
                    f"above your default budget of "
                    f"₹{profile['budget']}. "
                    f"{extra} Reply yes to approve "
                    "the higher budget?",
                    "budget_confirmation",
                    existing
                )

            # Add dish through MCP
            await tool(
                "add_to_cart",
                **args
            )

            # Stop at preview
            return await preview_cart()

        except store.CommerceError as exc:

            state.pop("pending", None)
            state.pop("preview", None)
            state.pop("proposal", None)
            state.pop("budget_approved", None)
            state.pop("cancel_proposal", None)
            state.pop("high_approved", None)

            return await finish(
                f"Unable to complete the request: {exc}",
                "error"
            )
