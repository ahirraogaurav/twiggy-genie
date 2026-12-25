import unittest
from unittest.mock import patch, AsyncMock
from contextlib import asynccontextmanager
from twiggy.agent import Plan, explain_no_match
from twiggy.agent import run_turn
from twiggy.agent import requested_allergen_conflicts


class TestAgentConflicts(unittest.TestCase):

    def test_conflicting_peanut_request(self):

        result = requested_allergen_conflicts(
            "I am allergic to peanuts, but order "
            "something containing peanuts."
        )

        self.assertEqual(result, ["peanut"])

    def test_saved_allergen_conflict(self):

        result = requested_allergen_conflicts(
            "Order something with peanuts",
            ["peanut"]
        )

        self.assertEqual(result, ["peanut"])

    def test_dairy_conflict(self):

        result = requested_allergen_conflicts(
            "I am allergic to dairy, but order "
            "something with milk"
        )

        self.assertEqual(result, ["dairy"])

    def test_normal_allergen_exclusion(self):

        result = requested_allergen_conflicts(
            "Order a vegetarian meal without peanuts",
            ["peanut"]
        )

        self.assertEqual(result, [])

    def test_peanut_free_request(self):

        result = requested_allergen_conflicts(
            "Find a peanut-free meal",
            ["peanut"]
        )

        self.assertEqual(result, [])

    def test_negative_inclusion(self):

        result = requested_allergen_conflicts(
            "Do not order anything containing peanuts",
            ["peanut"]
        )

        self.assertEqual(result, [])

    def test_normal_request(self):

        result = requested_allergen_conflicts(
            "Order a spicy vegetarian meal under 300"
        )

        self.assertEqual(result, [])
class TestAgentConflictIntegration(
    unittest.IsolatedAsyncioTestCase
):

    async def test_conflict_clears_pending_approval(self):

        state = {
            "pending": "order",
            "preview": {
                "confirmation_id": "test-confirmation"
            },
            "budget_approved": True,
            "high_approved": True,
            "last_order": "TG-TEST"
        }

        profile = {
            "diet": "veg",
            "allergens": ["peanut"],
            "budget": 500,
            "city": "Bengaluru"
        }

        @asynccontextmanager
        async def fake_session(token):
            yield object()

        emit = AsyncMock()

        with (
            patch(
                "twiggy.agent.store.chat_get",
                return_value=state
            ),
            patch(
                "twiggy.agent.store.get_profile",
                return_value=profile
            ),
            patch(
                "twiggy.agent.store.chat_put"
            ) as save_state,
            patch(
                "twiggy.agent.mcp_session",
                new=fake_session
            ),
            patch(
                "twiggy.agent.call_mcp",
                new_callable=AsyncMock
            ) as call_tool
        ):

            await run_turn(
                "test-user",
                "test-token",
                "Order something containing peanuts",
                emit
            )

            call_tool.assert_not_awaited()

            self.assertNotIn("pending", state)
            self.assertNotIn("preview", state)
            self.assertNotIn("budget_approved", state)
            self.assertNotIn("high_approved", state)

            self.assertEqual(
                state["last_order"],
                "TG-TEST"
            )

            save_state.assert_called_once()

            answers = [
                call.args[0]
                for call in emit.await_args_list
                if call.args[0]["type"] == "answer"
            ]

            self.assertEqual(len(answers), 1)

            self.assertEqual(
                answers[0]["action"],
                "clarify"
            )
class TestFailureResponses(unittest.TestCase):

    def setUp(self):

        self.profile = {
            "city": "Bengaluru",
            "diet": "veg",
            "allergens": ["peanut"],
            "budget": 500
        }

        self.cart = {"total": 0}

    def test_impossible_budget(self):

        plan = Plan(
            diet="veg",
            max_total=10
        )

        response = explain_no_match(
            plan,
            self.profile,
            self.cart
        )

        self.assertIn("₹10", response)
        self.assertIn("vegetarian", response)
        self.assertIn("Bengaluru", response)

    def test_unavailable_dish(self):

        plan = Plan(
            query="chicken biryani",
            diet="veg"
        )

        response = explain_no_match(
            plan,
            self.profile,
            self.cart
        )

        self.assertIn("chicken biryani", response)
        self.assertIn("vegetarian", response)

    def test_allergen_and_delivery_constraints(self):

        plan = Plan(
            max_eta=15,
            allergens=["dairy"]
        )

        response = explain_no_match(
            plan,
            self.profile,
            self.cart
        )

        self.assertIn("peanut", response)
        self.assertIn("dairy", response)
        self.assertIn("15 minutes", response)

    def test_existing_cart_preserved(self):

        plan = Plan(max_total=100)

        response = explain_no_match(
            plan,
            self.profile,
            {"total": 272}
        )

        self.assertIn("₹272", response)
        self.assertIn(
            "haven't changed your cart",
            response
        )
if __name__ == "__main__":
    unittest.main()