from __future__ import annotations

import unittest
from dataclasses import replace
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from ipo_monitor.errors import DataMatchError
from ipo_monitor.parsers import parse_chittorgarh_api, parse_ipo_watch
from ipo_monitor.service import build_alert_records, format_alert

FIXTURES = Path(__file__).parent / "fixtures"


def fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


class ServiceTests(unittest.TestCase):
    def test_successful_cross_source_match_and_exact_output_fields(self) -> None:
        alerts = build_alert_records(
            parse_ipo_watch(fixture("ipowatch_success.html")),
            parse_chittorgarh_api(fixture("chittorgarh_success.json")),
            datetime(2026, 9, 11).date(),
        )
        self.assertEqual(1, len(alerts))
        checked = datetime(2026, 9, 11, 15, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
        message = format_alert(alerts[0], checked)
        self.assertEqual(
            "\n".join(
                (
                    "IPO name: Alpha Systems",
                    "GMP amount: ₹40",
                    "GMP percentage: 40%",
                    "IPO closing date: 11-Sep-2026",
                    "Retail Individual Investor subscription: 3.75x",
                    "IPO allotment chance: 26.67%",
                    "Sources: IPO Watch; Chittorgarh",
                    "Check time: 11-Sep-2026 15:00 IST",
                )
            ),
            message,
        )
        self.assertNotIn("Price Band", message)
        self.assertNotIn("Issue price", message)

    def test_unmatched_subscription_data_fails_before_any_alert(self) -> None:
        with self.assertRaisesRegex(DataMatchError, "matched 0"):
            build_alert_records(
                parse_ipo_watch(fixture("ipowatch_success.html")),
                parse_chittorgarh_api(fixture("chittorgarh_unmatched.json")),
                datetime(2026, 9, 11).date(),
            )

    def test_no_qualifying_ipos_produces_no_alerts(self) -> None:
        alerts = build_alert_records(
            parse_ipo_watch(fixture("ipowatch_no_qualifying.html")),
            parse_chittorgarh_api(fixture("chittorgarh_success.json")),
            datetime(2026, 9, 11).date(),
        )
        self.assertEqual([], alerts)

    def test_qualifying_ipo_not_closing_today_produces_no_alert(self) -> None:
        alerts = build_alert_records(
            parse_ipo_watch(fixture("ipowatch_success.html")),
            parse_chittorgarh_api(fixture("chittorgarh_success.json")),
            datetime(2026, 9, 12).date(),
        )
        self.assertEqual([], alerts)

    def test_zero_subscription_fails_instead_of_dividing(self) -> None:
        subscriptions = parse_chittorgarh_api(fixture("chittorgarh_success.json"))
        subscriptions[0] = replace(subscriptions[0], retail_times=Decimal("0"))
        with self.assertRaisesRegex(DataMatchError, "zero retail subscription"):
            build_alert_records(
                parse_ipo_watch(fixture("ipowatch_success.html")),
                subscriptions,
                datetime(2026, 9, 11).date(),
            )


if __name__ == "__main__":
    unittest.main()
