import unittest
import os

import httpx


BASE_URL = os.getenv(
    "TEST_BASE_URL",
    "http://127.0.0.1:8000"
)


class TestTwiggyAPI(unittest.TestCase):

    def setUp(self):

        self.client = httpx.Client(
            base_url=BASE_URL,
            timeout=30
        )

    def tearDown(self):

        self.client.close()

    def create_user(self):

        response = self.client.post(
            "/api/eval/token",
            json={
                "diet": "veg",
                "allergens": ["peanut"],
                "city": "Bengaluru",
                "budget": 500
            }
        )

        self.assertEqual(response.status_code, 200)

        return {
            "Authorization":
                "Bearer " + response.json()["token"]
        }

    def test_health(self):

        response = self.client.get("/health")

        self.assertEqual(response.status_code, 200)

    def test_authentication_required(self):

        response = self.client.get("/api/profile")

        self.assertEqual(response.status_code, 401)

    def test_profile(self):

        headers = self.create_user()

        response = self.client.get(
            "/api/profile",
            headers=headers
        )

        self.assertEqual(response.status_code, 200)

        profile = response.json()

        self.assertEqual(profile["diet"], "veg")

        self.assertIn("peanut", profile["allergens"])

    def test_invalid_confirmation(self):

        headers = self.create_user()

        response = self.client.post(
            "/api/orders/place",
            headers=headers,
            json={
                "confirmation_id":
                    "invalid-confirmation-id"
            }
        )

        self.assertIn(
            response.status_code,
            (400, 404, 409, 422)
        )

    def test_favorites_isolation(self):

        user_a = self.create_user()
        user_b = self.create_user()

        response = self.client.post(
            "/api/favorites/D0001",
            headers=user_a
        )

        self.assertEqual(response.status_code, 200)

        favorites_a = self.client.get(
            "/api/favorites",
            headers=user_a
        )

        favorites_b = self.client.get(
            "/api/favorites",
            headers=user_b
        )

        self.assertEqual(favorites_a.status_code, 200)
        self.assertEqual(favorites_b.status_code, 200)

        self.assertEqual(
            favorites_a.json()["total"], 1
        )

        self.assertEqual(
            favorites_b.json()["total"], 0
        )


if __name__ == "__main__":

    unittest.main()