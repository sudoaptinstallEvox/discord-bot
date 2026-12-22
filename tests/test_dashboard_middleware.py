## By j6hf - test_dashboard_middleware.py
## Pas de betises avec mon bot

import unittest
import time

from dashboard import Dashboard


class Request(dict):
    path = "/login"
    method = "GET"
    match_info = {"lang": "fr"}
    headers = {"Accept-Language": "fr"}
    cookies = {}


class DashboardMiddlewareTests(unittest.IsolatedAsyncioTestCase):
    def test_expired_oauth_state_cleanup_is_debug_not_warning(self):
        dashboard = Dashboard.__new__(Dashboard)
        dashboard.states = {"expired": time.time() - 1}
        dashboard.sessions = {}

        with self.assertLogs("monbot.dashboard", level="DEBUG") as captured:
            dashboard._cleanup()

        self.assertEqual(dashboard.states, {})
        self.assertEqual(len(captured.output), 1)
        self.assertTrue(captured.output[0].startswith("DEBUG:"))

    async def test_login_redirect_returns_response_with_security_headers(self):
        dashboard = Dashboard.__new__(Dashboard)
        dashboard.states = {}
        dashboard.sessions = {}
        dashboard.client_id = "123456789012345678"
        dashboard.public_url = "https://example.test"
        dashboard.secure_cookie = True

        response = await dashboard._headers(Request(), dashboard._login)

        self.assertEqual(response.status, 302)
        self.assertTrue(
            response.headers["Location"].startswith(
                "https://discord.com/oauth2/authorize?"
            )
        )
        self.assertIn("X-Content-Type-Options", response.headers)
        self.assertIn("monbot_oauth_state", response.cookies)

    async def test_middleware_returns_logged_server_error_for_missing_handler_response(self):
        dashboard = Dashboard.__new__(Dashboard)
        dashboard.secure_cookie = False

        async def handler(request):
            return None

        with self.assertLogs("monbot.dashboard", level="ERROR"):
            response = await dashboard._headers(Request(), handler)

        self.assertEqual(response.status, 500)


if __name__ == "__main__":
    unittest.main()
