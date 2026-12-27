import os
import subprocess
import sys
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from unittest import mock

from garmin_core import tools

ROOT = Path(__file__).resolve().parent.parent


class _FrozenDatetime(datetime):
    """31.12.2026, 23:30 UTC: in Zürich ist schon der 1.1.2027."""

    @classmethod
    def now(cls, tz=None):
        instant = datetime(2026, 12, 31, 23, 30, tzinfo=timezone.utc)
        return instant.astimezone(tz) if tz else instant.replace(tzinfo=None)


@mock.patch.object(tools, "datetime", _FrozenDatetime)
class DateTest(unittest.TestCase):
    def test_timezone_decides_today_and_yesterday(self):
        with mock.patch.dict(os.environ, {"GARMIN_TIMEZONE": "Europe/Zurich"}):
            self.assertEqual(tools._d("today"), "2027-01-01")
            self.assertEqual(tools._d("yesterday"), "2026-12-31")

    def test_without_variable_system_time_applies(self):
        with mock.patch.dict(os.environ):
            os.environ.pop("GARMIN_TIMEZONE", None)
            self.assertEqual(tools._d("today"), "2026-12-31")

    def test_explicit_date_is_unchanged(self):
        self.assertEqual(tools._d("2026-05-04"), date(2026, 5, 4).isoformat())


class TokenCacheTest(unittest.TestCase):
    def _cache_path(self, value):
        env = {k: v for k, v in os.environ.items() if k != "GARMIN_TOKEN_CACHE_FILE"}
        if value:
            env["GARMIN_TOKEN_CACHE_FILE"] = value
        code = "from garmin_core import client; print(client._auth.bearer_token_cache_file)"
        out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, check=True)
        return Path(out.stdout.strip())

    def test_default_path(self):
        self.assertEqual(self._cache_path(None).name, "connect-personal-api-bearer-token.json")

    def test_path_from_variable(self):
        self.assertEqual(self._cache_path("/tmp/garmin-token.json"), Path("/tmp/garmin-token.json"))


if __name__ == "__main__":
    unittest.main()
