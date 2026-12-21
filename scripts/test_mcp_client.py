import asyncio
import json
import sys
import httpx

from pathlib import Path

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1])
)

from twiggy.agent import (
    parse_plan,
    mcp_session,
    call_mcp
)


async def main():

    # Create a fresh authenticated user
    async with httpx.AsyncClient() as client:

        response = await client.post(
            "http://127.0.0.1:8000/api/eval/token",
            json={
                "diet": "veg",
                "allergens": ["peanut"],
                "city": "Bengaluru",
                "budget": 500
            }
        )

        response.raise_for_status()

        token = response.json()["token"]

    request = (
        "Order something spicy under 300 "
        "that arrives in 30 minutes, "
        "no peanuts, I am vegetarian"
    )

    # Interpret user request
    plan, usage = await parse_plan(request)

    print("\n===== AI PLAN =====")
    print(plan.model_dump_json(indent=2))

    # Connect to MCP server
    async with mcp_session(token) as session:

        tools = await session.list_tools()

        print("\n===== AVAILABLE MCP TOOLS =====")

        for tool in tools.tools:

            print(tool.name)

        # Search using the extracted preferences
        result = await call_mcp(
            session,
            "search_restaurants",
            query=plan.query,
            cuisine=plan.cuisine,
            diet=plan.diet,
            max_price=plan.max_total,
            max_eta_minutes=plan.max_eta,
            exclude_allergens=plan.allergens,
            min_spice=plan.min_spice,
            max_spice=plan.max_spice
        )

        print("\n===== MCP SEARCH RESULT =====")

        print(
            json.dumps(result, indent=2)
        )


if __name__ == "__main__":

    asyncio.run(main())