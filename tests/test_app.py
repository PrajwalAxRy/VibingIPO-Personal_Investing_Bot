from __future__ import annotations

import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from ipo_monitor.app import run
from ipo_monitor.errors import SourceUnavailableError

FIXTURES = Path(__file__).parent / "fixtures"


def fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


class ApplicationTests(unittest.TestCase):
    @patch.dict(
        "os.environ",
        {"TELEGRAM_BOT_TOKEN": "fixture-token", "TELEGRAM_CHAT_ID": "fixture-chat"},
        clear=True,
    )
    @patch("ipo_monitor.app.send_telegram_message")
    @patch("ipo_monitor.app.fetch_text")
    def test_no_qualifying_ipos_fetches_both_sources_and_sends_nothing(
        self, fetch_mock, send_mock
    ) -> None:
        fetch_mock.side_effect = (
            fixture("ipowatch_no_qualifying.html"),
            fixture("chittorgarh_landing.html"),
            fixture("chittorgarh_success.json"),
            fixture("chittorgarh_success.json"),
        )
        now = datetime(2026, 9, 11, 15, 0, tzinfo=ZoneInfo("Asia/Kolkata"))

        sent = run(now)

        self.assertEqual(0, sent)
        self.assertEqual(4, fetch_mock.call_count)
        send_mock.assert_not_called()

    @patch.dict(
        "os.environ",
        {"TELEGRAM_BOT_TOKEN": "fixture-token", "TELEGRAM_CHAT_ID": "fixture-chat"},
        clear=True,
    )
    @patch("ipo_monitor.app.send_telegram_message")
    @patch("ipo_monitor.app.fetch_text")
    def test_blocked_source_sends_named_diagnostic_and_fails(
        self, fetch_mock, send_mock
    ) -> None:
        fetch_mock.return_value = fixture("blocked_source.html")
        now = datetime(2026, 9, 11, 15, 0, tzinfo=ZoneInfo("Asia/Kolkata"))

        with self.assertRaises(SourceUnavailableError):
            run(now)

        send_mock.assert_called_once()
        diagnostic = send_mock.call_args.args[2]
        self.assertIn("IPO Watch", diagnostic)
        self.assertIn("unavailable or blocked", diagnostic)
        self.assertIn("No normal market alert", diagnostic)


if __name__ == "__main__":
    unittest.main()
