import os
import uuid
import unittest

import httpx


BASE_URL = os.getenv(
    "TEST_BASE_URL",
    "http://127.0.0.1:8000"
).rstrip("/")


class TestAccountSecurity(unittest.TestCase):

    PASSWORD = "TwiggyTestPassword2026!"
    NEW_PASSWORD = "TwiggyNewPassword2026!"

    @classmethod
    def setUpClass(cls):

        cls.client = httpx.Client(
            base_url=BASE_URL,
            timeout=60
        )

    @classmethod
    def tearDownClass(cls):

        cls.client.close()

    def register_user(self):

        email = (
            f"security-{uuid.uuid4().hex[:12]}"
            "@example.test"
        )

        response = self.client.post(
            "/api/auth/signup",
            json={
                "name": "Security Test",
                "email": email,
                "password": self.PASSWORD,
                "city": "Pune",
                "diet": "veg",
                "allergens": ["peanut"],
                "budget": 500,
                "address": "Test address"
            }
        )

        self.assertEqual(
            response.status_code,
            200
        )

        data = response.json()

        return email, data["token"]

    def headers(self, token):

        return {
            "Authorization": f"Bearer {token}"
        }

    def login(self, email, password):

        return self.client.post(
            "/api/auth/login",
            json={
                "email": email,
                "password": password
            }
        )

    # TEST 1: Authentication required

    def test_unauthorized_password_change(self):

        response = self.client.put(
            "/api/auth/change-password",
            json={
                "current_password": self.PASSWORD,
                "new_password": self.NEW_PASSWORD,
                "confirm_password": self.NEW_PASSWORD
            }
        )

        self.assertEqual(
            response.status_code,
            401
        )

    # TEST 2: Incorrect current password

    def test_wrong_current_password(self):

        email, token = self.register_user()

        response = self.client.put(
            "/api/auth/change-password",
            headers=self.headers(token),
            json={
                "current_password": "WrongPassword123",
                "new_password": self.NEW_PASSWORD,
                "confirm_password": self.NEW_PASSWORD
            }
        )

        self.assertEqual(
            response.status_code,
            400
        )

    # TEST 3: Password confirmation mismatch

    def test_password_mismatch(self):

        email, token = self.register_user()

        response = self.client.put(
            "/api/auth/change-password",
            headers=self.headers(token),
            json={
                "current_password": self.PASSWORD,
                "new_password": self.NEW_PASSWORD,
                "confirm_password": "DifferentPassword123"
            }
        )

        self.assertEqual(
            response.status_code,
            400
        )

    # TEST 4: Successful password change

    def test_successful_password_change(self):

        email, token = self.register_user()

        response = self.client.put(
            "/api/auth/change-password",
            headers=self.headers(token),
            json={
                "current_password": self.PASSWORD,
                "new_password": self.NEW_PASSWORD,
                "confirm_password": self.NEW_PASSWORD
            }
        )

        self.assertEqual(
            response.status_code,
            200
        )

        old_token = self.client.get(
            "/api/profile",
            headers=self.headers(token)
        )

        self.assertEqual(
            old_token.status_code,
            401
        )

        old_login = self.login(
            email,
            self.PASSWORD
        )

        self.assertEqual(
            old_login.status_code,
            401
        )

        new_login = self.login(
            email,
            self.NEW_PASSWORD
        )

        self.assertEqual(
            new_login.status_code,
            200
        )

    # TEST 5: Duplicate email protection

    def test_duplicate_email(self):

        first_email, first_token = self.register_user()

        second_email, second_token = self.register_user()

        response = self.client.put(
            "/api/auth/change-email",
            headers=self.headers(first_token),
            json={
                "new_email": second_email.upper(),
                "current_password": self.PASSWORD
            }
        )

        self.assertEqual(
            response.status_code,
            409
        )

    # TEST 6: Successful email change

    def test_successful_email_change(self):

        email, token = self.register_user()

        new_email = (
            f"updated-{uuid.uuid4().hex[:12]}"
            "@example.test"
        )

        original_profile = self.client.get(
            "/api/profile",
            headers=self.headers(token)
        ).json()

        response = self.client.put(
            "/api/auth/change-email",
            headers=self.headers(token),
            json={
                "new_email": new_email,
                "current_password": self.PASSWORD
            }
        )

        self.assertEqual(
            response.status_code,
            200
        )

        revoked_session = self.client.get(
            "/api/profile",
            headers=self.headers(token)
        )

        self.assertEqual(
            revoked_session.status_code,
            401
        )

        old_login = self.login(
            email,
            self.PASSWORD
        )

        self.assertEqual(
            old_login.status_code,
            401
        )

        new_login = self.login(
            new_email.upper(),
            self.PASSWORD
        )

        self.assertEqual(
            new_login.status_code,
            200
        )

        new_token = new_login.json()["token"]

        profile_response = self.client.get(
            "/api/profile",
            headers=self.headers(new_token)
        )

        self.assertEqual(
            profile_response.status_code,
            200
        )

        profile = profile_response.json()

        self.assertEqual(
            profile["email"],
            new_email
        )

        for field in [
            "name",
            "city",
            "diet",
            "budget",
            "address",
            "allergens"
        ]:

            self.assertEqual(
                profile[field],
                original_profile[field]
            )

        self.assertNotIn(
            "password",
            profile
        )




    # TEST 7: Reject incorrect current password

    def test_recovery_wrong_password(self):

        email, token = self.register_user()

        response = self.client.post(
            "/api/auth/recovery-code",
            headers=self.headers(token),
            json={
                "current_password": "WrongPassword123"
            }
        )

        self.assertEqual(
            response.status_code,
            400
        )

        self.assertNotIn(
            "recovery_code",
            response.json()
        )

    # TEST 8: Successful recovery and single use

    def test_password_recovery_single_use(self):

        email, token = self.register_user()

        generated = self.client.post(
            "/api/auth/recovery-code",
            headers=self.headers(token),
            json={
                "current_password": self.PASSWORD
            }
        )

        self.assertEqual(
            generated.status_code,
            200
        )

        code = generated.json()["recovery_code"]

        payload = {
            "email": email,
            "recovery_code": code,
            "new_password": self.NEW_PASSWORD,
            "confirm_password": self.NEW_PASSWORD
        }

        reset = self.client.post(
            "/api/auth/reset-password",
            json=payload
        )

        self.assertEqual(
            reset.status_code,
            200
        )

        revoked_token = self.client.get(
            "/api/profile",
            headers=self.headers(token)
        )

        self.assertEqual(
            revoked_token.status_code,
            401
        )

        old_login = self.login(
            email,
            self.PASSWORD
        )

        self.assertEqual(
            old_login.status_code,
            401
        )

        new_login = self.login(
            email,
            self.NEW_PASSWORD
        )

        self.assertEqual(
            new_login.status_code,
            200
        )

        replay = self.client.post(
            "/api/auth/reset-password",
            json=payload
        )

        self.assertEqual(
            replay.status_code,
            400
        )

    # TEST 9: Recovery codes are user-specific

    def test_recovery_wrong_email(self):

        email, token = self.register_user()

        generated = self.client.post(
            "/api/auth/recovery-code",
            headers=self.headers(token),
            json={
                "current_password": self.PASSWORD
            }
        )

        self.assertEqual(
            generated.status_code,
            200
        )

        response = self.client.post(
            "/api/auth/reset-password",
            json={
                "email": "different-user@example.test",
                "recovery_code": generated.json()[
                    "recovery_code"
                ],
                "new_password": self.NEW_PASSWORD,
                "confirm_password": self.NEW_PASSWORD
            }
        )

        self.assertEqual(
            response.status_code,
            400
        )

    # TEST 10: Regeneration invalidates old code

    def test_recovery_regeneration(self):

        email, token = self.register_user()

        first = self.client.post(
            "/api/auth/recovery-code",
            headers=self.headers(token),
            json={
                "current_password": self.PASSWORD
            }
        )

        self.assertEqual(
            first.status_code,
            200
        )

        second = self.client.post(
            "/api/auth/recovery-code",
            headers=self.headers(token),
            json={
                "current_password": self.PASSWORD
            }
        )

        self.assertEqual(
            second.status_code,
            200
        )

        self.assertNotEqual(
            first.json()["recovery_code"],
            second.json()["recovery_code"]
        )

        response = self.client.post(
            "/api/auth/reset-password",
            json={
                "email": email,
                "recovery_code": first.json()[
                    "recovery_code"
                ],
                "new_password": self.NEW_PASSWORD,
                "confirm_password": self.NEW_PASSWORD
            }
        )

        self.assertEqual(
            response.status_code,
            400
        )

if __name__ == "__main__":

    unittest.main()