from __future__ import annotations

import unittest
from decimal import Decimal
from pathlib import Path

from ipo_monitor.errors import SourceLayoutError, SourceUnavailableError
from ipo_monitor.parsers import parse_chittorgarh_api, parse_ipo_watch
from ipo_monitor.service import qualifying_ipos

FIXTURES = Path(__file__).parent / "fixtures"


def fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


class IpoWatchParserTests(unittest.TestCase):
    def test_successful_parsing(self) -> None:
        records = parse_ipo_watch(fixture("ipowatch_success.html"))
        self.assertEqual(4, len(records))
        self.assertEqual("Alpha Systems", records[0].name)
        self.assertEqual("₹40", records[0].gmp_amount_text)
        self.assertEqual(Decimal("40.00"), records[0].gmp_percentage)
        self.assertEqual((11, 9), (records[0].closing_day, records[0].closing_month))
        self.assertEqual("Open", records[0].status)
        self.assertEqual("Beta Industries", records[1].name)

    def test_no_qualifying_ipos_includes_strict_threshold(self) -> None:
        records = parse_ipo_watch(fixture("ipowatch_no_qualifying.html"))
        self.assertEqual([], qualifying_ipos(records))

    def test_blocked_source_response(self) -> None:
        with self.assertRaisesRegex(SourceUnavailableError, "IPO Watch.*blocked"):
            parse_ipo_watch(fixture("blocked_source.html"))

    def test_renamed_required_column_fails_closed(self) -> None:
        with self.assertRaisesRegex(SourceLayoutError, "renamed, missing"):
            parse_ipo_watch(fixture("ipowatch_renamed_column.html"))


class ChittorgarhParserTests(unittest.TestCase):
    def test_successful_parsing(self) -> None:
        records = parse_chittorgarh_api(fixture("chittorgarh_success.json"))
        self.assertEqual(1, len(records))
        self.assertEqual("Alpha Systems Ltd.", records[0].name)
        self.assertEqual(Decimal("3.75"), records[0].retail_times)
        self.assertEqual("2026-09-11", records[0].closing_date.isoformat())

    def test_renamed_required_column_fails_closed(self) -> None:
        with self.assertRaisesRegex(SourceLayoutError, r"Retail \(x\)"):
            parse_chittorgarh_api(fixture("chittorgarh_renamed_column.json"))

    def test_duplicated_column_fails_closed(self) -> None:
        with self.assertRaisesRegex(SourceLayoutError, "duplicate JSON key"):
            parse_chittorgarh_api(fixture("chittorgarh_duplicate_column.json"))


if __name__ == "__main__":
    unittest.main()
