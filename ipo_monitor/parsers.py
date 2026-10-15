from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser
from typing import Any

from .errors import SourceLayoutError, SourceUnavailableError
from .models import GmpRecord, SubscriptionRecord

IPO_WATCH = "IPO Watch"
CHITTORGARH = "Chittorgarh"

IPO_WATCH_HEADERS = (
    "Company",
    "GMP*",
    "Trend",
    "Price Band",
    "Est. Gain",
    "Date",
)

_IPO_WATCH_STATUSES = ("Open", "Closed", "Upcoming")

CHITTORGARH_COLUMNS = (
    "~id",
    "Company",
    "~URLRewrite_Folder_Name",
    "Closing Date",
    "Issue Amount (Rs.cr.)",
    "QIB (x)",
    "sNII (x)",
    "bNII (x)",
    "NII (x)",
    "Retail (x)",
    "Employee (x)",
    "Shareholder (x)",
    "Others (x)",
    "Total (x)",
    "Applications",
    "~Issue_Close_Date",
    "~Issue_Open_Date",
    "~Highlight_Row",
    "~isin",
    "~bse_script_code",
    "~nse_symbol",
    "Subscription as on",
    "~issue_open_date_plan",
)

_BLOCK_MARKERS = (
    "attention required! | cloudflare",
    "cf-chl-",
    "cloudflare ray id",
    "verify you are human",
    "checking your browser",
    "captcha",
    "access denied",
    "request blocked",
)

_MONTHS = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}


def ensure_not_blocked(source: str, body: str) -> None:
    lowered = body.lower()
    marker = next((item for item in _BLOCK_MARKERS if item in lowered), None)
    if marker:
        raise SourceUnavailableError(source, f"anti-bot or access-denied response ({marker})")
    if not body.strip():
        raise SourceUnavailableError(source, "empty response")


@dataclass
class _Cell:
    text: str


class _TableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: list[list[list[_Cell]]] = []
        self._table_depth = 0
        self._table: list[list[_Cell]] | None = None
        self._row: list[_Cell] | None = None
        self._cell_parts: list[str] | None = None
        self.structural_error: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "table":
            if self._table_depth == 0:
                self._table = []
                self.tables.append(self._table)
            self._table_depth += 1
        elif self._table is not None and tag == "tr":
            self._row = []
            self._table.append(self._row)
        elif self._row is not None and tag in {"th", "td"}:
            if self._cell_parts is not None:
                self.structural_error = "nested table cells"
            if attributes.get("colspan") not in {None, "1"} or attributes.get("rowspan") not in {
                None,
                "1",
            }:
                self.structural_error = "rowspan/colspan appeared in a data table"
            self._cell_parts = []

    def handle_data(self, data: str) -> None:
        if self._cell_parts is not None:
            self._cell_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag in {"th", "td"} and self._cell_parts is not None:
            if self._row is None:
                self.structural_error = "cell outside a row"
            else:
                text = " ".join("".join(self._cell_parts).split())
                self._row.append(_Cell(text=text))
            self._cell_parts = None
        elif tag == "tr":
            self._row = None
        elif tag == "table" and self._table is not None:
            self._table_depth -= 1
            if self._table_depth == 0:
                self._table = None


class _AnchorTextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.anchor_depth = 0
        self.anchors: list[list[str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a":
            self.anchor_depth += 1
            self.anchors.append([])

    def handle_data(self, data: str) -> None:
        if self.anchor_depth and self.anchors:
            self.anchors[-1].append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self.anchor_depth:
            self.anchor_depth -= 1


def _parse_closing_day_month(value: str) -> tuple[int, int]:
    match = re.fullmatch(
        r"\s*\d{1,2}\s*[-\N{EN DASH}]\s*(\d{1,2})\s+([A-Za-z]+)\s*", value
    )
    if not match:
        raise SourceLayoutError(IPO_WATCH, f"unexpected IPO date range {value!r}")
    day = int(match.group(1))
    month_text = match.group(2).lower()
    month = _MONTHS.get(month_text)
    if month is None or not 1 <= day <= 31:
        raise SourceLayoutError(IPO_WATCH, f"invalid IPO closing date {value!r}")
    return day, month


def _parse_gmp_amount(value: str) -> str:
    if not re.fullmatch(r"₹\s*[+-]?\d[\d,]*(?:\.\d+)?", value):
        raise SourceLayoutError(IPO_WATCH, f"unexpected GMP amount {value!r}")
    return "₹" + value.removeprefix("₹").strip()


def _parse_gmp_percentage(value: str) -> Decimal:
    match = re.search(r"\(([+-]?\d+(?:\.\d+)?)%\)\s*$", value)
    if not match:
        raise SourceLayoutError(IPO_WATCH, f"unexpected estimated-listing value {value!r}")
    try:
        return Decimal(match.group(1))
    except InvalidOperation as exc:
        raise SourceLayoutError(IPO_WATCH, f"invalid GMP percentage {value!r}") from exc


def _parse_company_and_status(value: str, row_number: int) -> tuple[str, str]:
    # IPO Watch renders the status badge inside the Company cell. Depending on
    # the surrounding markup, its visible text can be joined to the name with
    # or without whitespace (for example, "Paras HealthcareUpcoming").
    statuses = "|".join(_IPO_WATCH_STATUSES)
    match = re.fullmatch(rf"(.+?)(?:\s*)({statuses})", value)
    if not match:
        raise SourceLayoutError(
            IPO_WATCH,
            f"row {row_number} Company does not end with a recognized status",
        )
    name = match.group(1).strip()
    if not name:
        raise SourceLayoutError(IPO_WATCH, f"row {row_number} has a blank IPO name")
    return name, match.group(2)


def parse_ipo_watch(body: str) -> list[GmpRecord]:
    ensure_not_blocked(IPO_WATCH, body)
    parser = _TableParser()
    parser.feed(body)
    if parser.structural_error:
        raise SourceLayoutError(IPO_WATCH, parser.structural_error)

    candidate_tables: list[list[list[_Cell]]] = []
    near_match_found = False
    for table in parser.tables:
        rows = [row for row in table if row]
        if not rows:
            continue
        headers = tuple(cell.text for cell in rows[0])
        if any(header in IPO_WATCH_HEADERS for header in headers):
            near_match_found = True
        if headers == IPO_WATCH_HEADERS:
            candidate_tables.append(rows)

    if len(candidate_tables) != 2:
        detail = (
            f"expected exactly two GMP tables with columns {list(IPO_WATCH_HEADERS)!r}; "
            f"found {len(candidate_tables)}"
        )
        if near_match_found:
            detail += " (a similar table had renamed, missing, added, or reordered columns)"
        raise SourceLayoutError(IPO_WATCH, detail)

    records: list[GmpRecord] = []
    for table in candidate_tables:
        for row_number, row in enumerate(table[1:], start=2):
            if len(row) != len(IPO_WATCH_HEADERS):
                raise SourceLayoutError(
                    IPO_WATCH,
                    f"row {row_number} has {len(row)} cells; expected {len(IPO_WATCH_HEADERS)}",
                )
            values = [cell.text for cell in row]
            company_and_status, amount, _, _, estimate, date_range = values
            name, status = _parse_company_and_status(company_and_status, row_number)
            closing_day, closing_month = _parse_closing_day_month(date_range)
            records.append(
                GmpRecord(
                    name=name,
                    gmp_amount_text=_parse_gmp_amount(amount),
                    gmp_percentage=_parse_gmp_percentage(estimate),
                    closing_day=closing_day,
                    closing_month=closing_month,
                    status=status,
                )
            )
    return records


def validate_chittorgarh_landing(body: str) -> None:
    ensure_not_blocked(CHITTORGARH, body)
    required_markers = (
        "Live IPO Subscription Status from BSE and NSE",
        '\\"reportInfo\\":[{\\"id\\":21',
    )
    missing = [marker for marker in required_markers if marker not in body]
    if missing:
        raise SourceLayoutError(
            CHITTORGARH,
            "live report page markers changed or disappeared",
        )


class _DuplicateKeyError(ValueError):
    pass


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise _DuplicateKeyError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def _invalid_json_constant(value: str) -> None:
    raise ValueError(f"invalid JSON numeric constant {value!r}")


def _company_name(company_html: Any, row_number: int) -> str:
    if not isinstance(company_html, str):
        raise SourceLayoutError(CHITTORGARH, f"row {row_number} Company is not text")
    parser = _AnchorTextParser()
    parser.feed(company_html)
    if len(parser.anchors) != 1:
        raise SourceLayoutError(
            CHITTORGARH, f"row {row_number} Company does not contain exactly one link"
        )
    name = " ".join("".join(parser.anchors[0]).split())
    if not name:
        raise SourceLayoutError(CHITTORGARH, f"row {row_number} Company link is blank")
    return name


def parse_chittorgarh_api(body: str) -> list[SubscriptionRecord]:
    ensure_not_blocked(CHITTORGARH, body)
    try:
        payload = json.loads(
            body,
            object_pairs_hook=_strict_object,
            parse_constant=_invalid_json_constant,
        )
    except ValueError as exc:
        raise SourceLayoutError(CHITTORGARH, f"invalid or structurally changed JSON: {exc}") from exc
    if not isinstance(payload, dict) or payload.get("msg") != 1:
        raise SourceUnavailableError(CHITTORGARH, "live report API returned an unsuccessful payload")
    rows = payload.get("reportTableData")
    if not isinstance(rows, list):
        raise SourceLayoutError(CHITTORGARH, "reportTableData is missing or is not a list")

    result: list[SubscriptionRecord] = []
    for row_number, row in enumerate(rows, start=1):
        if not isinstance(row, dict):
            raise SourceLayoutError(CHITTORGARH, f"row {row_number} is not an object")
        actual_columns = tuple(row.keys())
        if actual_columns != CHITTORGARH_COLUMNS:
            missing = [column for column in CHITTORGARH_COLUMNS if column not in row]
            added = [column for column in row if column not in CHITTORGARH_COLUMNS]
            raise SourceLayoutError(
                CHITTORGARH,
                f"row {row_number} columns differ; missing={missing!r}, added={added!r}, "
                "or column order changed",
            )
        name = _company_name(row["Company"], row_number)
        retail = row["Retail (x)"]
        # Chittorgarh legitimately leaves this cell blank for some trust/InvIT
        # historical rows. Such rows cannot satisfy a cross-source match and are
        # omitted; a qualifying IPO with a blank value will therefore fail closed
        # as unmatched in the service layer.
        if retail == "":
            continue
        if isinstance(retail, bool) or not isinstance(retail, (int, float)):
            raise SourceLayoutError(
                CHITTORGARH, f"row {row_number} Retail (x) is not numeric"
            )
        try:
            close_date = datetime.strptime(row["Closing Date"], "%d-%b-%Y").date()
        except (TypeError, ValueError) as exc:
            raise SourceLayoutError(
                CHITTORGARH, f"row {row_number} has an invalid Closing Date"
            ) from exc
        retail_decimal = Decimal(str(retail))
        if not retail_decimal.is_finite() or retail_decimal < 0:
            raise SourceLayoutError(
                CHITTORGARH, f"row {row_number} Retail (x) is not a non-negative number"
            )
        result.append(
            SubscriptionRecord(
                name=name,
                retail_times=retail_decimal,
                closing_date=close_date,
            )
        )
    return result


_IGNORED_NAME_TOKENS = {
    "co",
    "company",
    "india",
    "limited",
    "ltd",
    "private",
    "pvt",
}


def canonical_company_name(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    tokens = re.findall(r"[a-z0-9]+", normalized.lower().replace("&", " and "))
    kept = [token for token in tokens if token not in _IGNORED_NAME_TOKENS]
    return " ".join(kept)
