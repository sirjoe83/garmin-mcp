import os
import unittest
from unittest import mock

from starlette.testclient import TestClient

from api.index import create_app

TOKEN = "t" * 43
HEADERS = {"Accept": "application/json, text/event-stream"}


def _rpc(method, params=None):
    return {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}


class RemoteTest(unittest.TestCase):
    def setUp(self):
        env = mock.patch.dict(os.environ, {"MCP_AUTH_TOKEN": TOKEN})
        env.start()
        self.addCleanup(env.stop)
        # Fremder Hostname wie auf Vercel: darf nicht an der Host-Prüfung des SDK scheitern.
        self.client = TestClient(create_app(), base_url="https://example.vercel.app")
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)

    def _post(self, authorization=None, body=None, path="/mcp"):
        headers = dict(HEADERS)
        if authorization is not None:
            headers["Authorization"] = authorization
        return self.client.post(path, json=body or _rpc("tools/list"), headers=headers)

    def test_rejects_missing_or_wrong_credentials(self):
        for value in (None, "", "Bearer", "Bearer ", "Bearer falsch", TOKEN, f"Basic {TOKEN}", f"Bearer {TOKEN}x"):
            with self.subTest(value=value):
                response = self._post(value)
                self.assertEqual(response.status_code, 401)
                self.assertNotIn(TOKEN, response.text)

    def test_rejects_non_ascii_token(self):
        self.assertEqual(self._post("Bearer é".encode("latin-1")).status_code, 401)

    def test_rejects_other_paths_and_methods_without_token(self):
        self.assertEqual(self.client.get("/").status_code, 401)
        self.assertEqual(self.client.get("/mcp").status_code, 401)

    def test_rejects_everything_when_server_token_is_missing_or_short(self):
        for value in ("", "kurz"):
            with self.subTest(value=value), mock.patch.dict(os.environ, {"MCP_AUTH_TOKEN": value}):
                self.assertEqual(self._post(f"Bearer {value}").status_code, 401)
        with mock.patch.dict(os.environ):
            del os.environ["MCP_AUTH_TOKEN"]
            self.assertEqual(self._post(f"Bearer {TOKEN}").status_code, 401)

    def test_valid_token_lists_tools(self):
        response = self._post(f"Bearer {TOKEN}")
        self.assertEqual(response.status_code, 200, response.text)
        names = {tool["name"] for tool in response.json()["result"]["tools"]}
        self.assertEqual(len(names), 22)
        self.assertIn("get_sleep", names)

    def test_valid_token_calls_tool(self):
        with mock.patch("garmin_core.tools.call", return_value={"score": 80}) as call:
            response = self._post(
                f"Bearer {TOKEN}",
                _rpc("tools/call", {"name": "get_sleep", "arguments": {"date": "2026-05-04"}}),
            )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["result"]["content"][0]["text"], '{"score":80}')
        call.assert_called_once_with("get_daily_sleep", "2026-05-04")


if __name__ == "__main__":
    unittest.main()
