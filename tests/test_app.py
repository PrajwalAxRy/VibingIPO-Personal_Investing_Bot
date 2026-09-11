from __future__ import annotations

import unittest
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock, patch
from zoneinfo import ZoneInfo

from ipo_monitor.app import run
from ipo_monitor.completion import CompletionStore
from ipo_monitor.errors import SourceUnavailableError, TelegramError
from ipo_monitor.models import AlertRecord

FIXTURES = Path(__file__).parent / "fixtures"
NOW = datetime(2026, 9, 11, 15, 0, tzinfo=ZoneInfo("Asia/Kolkata"))


def fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def incomplete_store() -> Mock:
    store = Mock(spec=CompletionStore)
    store.is_complete.return_value = False
    return store


def successful_fetches(
    fetch_mock: Mock,
    ipo_watch_fixture: str = "ipowatch_success.html",
) -> None:
    fetch_mock.side_effect = (
        fixture(ipo_watch_fixture),
        fixture("chittorgarh_landing.html"),
        fixture("chittorgarh_success.json"),
        fixture("chittorgarh_unmatched.json"),
    )


class ApplicationTests(unittest.TestCase):
    @patch.dict(
        "os.environ",
        {"TELEGRAM_BOT_TOKEN": "fixture-token", "TELEGRAM_CHAT_ID": "fixture-chat"},
        clear=True,
    )
    @patch("ipo_monitor.app.send_telegram_message")
    @patch("ipo_monitor.app.fetch_text")
    def test_qualifying_success_sends_alert_then_marks_complete(
        self, fetch_mock: Mock, send_mock: Mock
    ) -> None:
        successful_fetches(fetch_mock)
        store = incomplete_store()

        sent = run(NOW, store)

        self.assertEqual(1, sent)
        send_mock.assert_called_once()
        self.assertIn("IPO name: Alpha Systems", send_mock.call_args.args[2])
        store.mark_complete.assert_called_once_with(NOW.date())

    @patch.dict(
        "os.environ",
        {"TELEGRAM_BOT_TOKEN": "fixture-token", "TELEGRAM_CHAT_ID": "fixture-chat"},
        clear=True,
    )
    @patch("ipo_monitor.app.send_telegram_message")
    @patch("ipo_monitor.app.fetch_text")
    def test_no_qualifying_ipos_sends_explicit_outcome_then_marks_complete(
        self, fetch_mock: Mock, send_mock: Mock
    ) -> None:
        successful_fetches(fetch_mock, "ipowatch_no_qualifying.html")
        store = incomplete_store()

        sent = run(NOW, store)

        self.assertEqual(0, sent)
        self.assertEqual(4, fetch_mock.call_count)
        send_mock.assert_called_once_with(
            "fixture-token", "fixture-chat", "No qualifying IPOs today."
        )
        store.mark_complete.assert_called_once_with(NOW.date())

    @patch.dict("os.environ", {}, clear=True)
    @patch("ipo_monitor.app.send_telegram_message")
    @patch("ipo_monitor.app.fetch_text")
    def test_same_day_completion_skips_configuration_fetch_and_send(
        self, fetch_mock: Mock, send_mock: Mock
    ) -> None:
        store = incomplete_store()
        store.is_complete.return_value = True

        sent = run(NOW, store)

        self.assertEqual(0, sent)
        store.is_complete.assert_called_once_with(NOW.date())
        fetch_mock.assert_not_called()
        send_mock.assert_not_called()
        store.mark_complete.assert_not_called()

    @patch.dict(
        "os.environ",
        {"TELEGRAM_BOT_TOKEN": "fixture-token", "TELEGRAM_CHAT_ID": "fixture-chat"},
        clear=True,
    )
    @patch("ipo_monitor.app.send_telegram_message")
    @patch("ipo_monitor.app.fetch_text")
    def test_source_failure_sends_diagnostic_without_marking_complete(
        self, fetch_mock: Mock, send_mock: Mock
    ) -> None:
        fetch_mock.return_value = fixture("blocked_source.html")
        store = incomplete_store()

        with self.assertRaises(SourceUnavailableError):
            run(NOW, store)

        send_mock.assert_called_once()
        diagnostic = send_mock.call_args.args[2]
        self.assertIn("IPO Watch", diagnostic)
        self.assertIn("No normal market alert", diagnostic)
        store.mark_complete.assert_not_called()

    @patch.dict(
        "os.environ",
        {"TELEGRAM_BOT_TOKEN": "fixture-token", "TELEGRAM_CHAT_ID": "fixture-chat"},
        clear=True,
    )
    @patch("ipo_monitor.app.send_telegram_message")
    @patch("ipo_monitor.app.fetch_text")
    def test_delivery_failure_does_not_mark_complete(
        self, fetch_mock: Mock, send_mock: Mock
    ) -> None:
        successful_fetches(fetch_mock)
        send_mock.side_effect = TelegramError("delivery failed")
        store = incomplete_store()

        with self.assertRaises(TelegramError):
            run(NOW, store)

        store.mark_complete.assert_not_called()

    @patch.dict(
        "os.environ",
        {"TELEGRAM_BOT_TOKEN": "fixture-token", "TELEGRAM_CHAT_ID": "fixture-chat"},
        clear=True,
    )
    @patch("ipo_monitor.app.build_alert_records")
    @patch("ipo_monitor.app.send_telegram_message")
    @patch("ipo_monitor.app.fetch_text")
    def test_partial_multi_alert_delivery_does_not_mark_complete(
        self,
        fetch_mock: Mock,
        send_mock: Mock,
        build_alerts_mock: Mock,
    ) -> None:
        successful_fetches(fetch_mock)
        build_alerts_mock.return_value = [
            AlertRecord(
                name=name,
                gmp_amount_text="₹40",
                gmp_percentage=Decimal("40"),
                closing_date=NOW.date(),
                retail_times=Decimal("4"),
                allotment_percentage=Decimal("25"),
            )
            for name in ("Alpha Systems", "Beta Systems")
        ]
        send_mock.side_effect = (None, TelegramError("second delivery failed"))
        store = incomplete_store()

        with self.assertRaises(TelegramError):
            run(NOW, store)

        self.assertEqual(2, send_mock.call_count)
        store.mark_complete.assert_not_called()

    @patch.dict(
        "os.environ",
        {"TELEGRAM_BOT_TOKEN": "fixture-token", "TELEGRAM_CHAT_ID": "fixture-chat"},
        clear=True,
    )
    @patch("ipo_monitor.app.send_telegram_message")
    @patch("ipo_monitor.app.fetch_text")
    def test_retry_after_delivery_failure_succeeds_and_marks_complete(
        self, fetch_mock: Mock, send_mock: Mock
    ) -> None:
        successful_fetches(fetch_mock)
        send_mock.side_effect = TelegramError("temporary delivery failure")
        store = incomplete_store()

        with self.assertRaises(TelegramError):
            run(NOW, store)

        successful_fetches(fetch_mock)
        send_mock.side_effect = None
        sent = run(NOW, store)

        self.assertEqual(1, sent)
        store.mark_complete.assert_called_once_with(NOW.date())


if __name__ == "__main__":
    unittest.main()
