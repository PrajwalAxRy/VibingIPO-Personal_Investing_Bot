from __future__ import annotations

import os
from datetime import datetime
from urllib.parse import quote
from zoneinfo import ZoneInfo

from .completion import CompletionStore, completion_store_from_environment
from .errors import (
    ConfigurationError,
    DataMatchError,
    SourceLayoutError,
    SourceUnavailableError,
)
from .http import fetch_text, send_telegram_message
from .parsers import (
    CHITTORGARH,
    IPO_WATCH,
    parse_chittorgarh_api,
    parse_ipo_watch,
    validate_chittorgarh_landing,
)
from .service import (
    build_alert_records,
    format_alert,
    format_diagnostic,
    format_no_qualifying,
)

IPO_WATCH_URL = "https://ipowatch.in/ipo-grey-market-premium-latest-ipo-gmp/"
CHITTORGARH_URL = (
    "https://www.chittorgarh.com/report/"
    "ipo-subscription-status-live-bidding-data-bse-nse/21/"
)
CHITTORGARH_API_BASE = "https://webnodejs.chittorgarh.com/cloud/report/data-read"
INDIA_TZ = ZoneInfo("Asia/Kolkata")


def _financial_year(now: datetime) -> str:
    start = now.year if now.month >= 4 else now.year - 1
    return f"{start}-{str(start + 1)[-2:]}"


def _chittorgarh_api_url(now: datetime, category: str) -> str:
    segments = (
        "21",
        "1",
        str(now.month),
        str(now.year),
        _financial_year(now),
        "0",
        category,
        "0",
    )
    path = "/".join(quote(item, safe="") for item in segments)
    return f"{CHITTORGARH_API_BASE}/{path}?search=0"


def _configuration() -> tuple[str, str]:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    missing = [
        name
        for name, value in (
            ("TELEGRAM_BOT_TOKEN", token),
            ("TELEGRAM_CHAT_ID", chat_id),
        )
        if not value
    ]
    if missing:
        raise ConfigurationError(
            "Missing required environment variable(s): " + ", ".join(missing)
        )
    return token, chat_id


def run(
    now: datetime | None = None,
    completion_store: CompletionStore | None = None,
) -> int:
    checked_at = (now or datetime.now(INDIA_TZ)).astimezone(INDIA_TZ)
    store = completion_store or completion_store_from_environment()
    if store.is_complete(checked_at.date()):
        return 0

    token, chat_id = _configuration()
    try:
        ipo_watch_body = fetch_text(IPO_WATCH_URL, IPO_WATCH)
        gmp_records = parse_ipo_watch(ipo_watch_body)

        landing_body = fetch_text(CHITTORGARH_URL, CHITTORGARH)
        validate_chittorgarh_landing(landing_body)
        subscription_records = []
        for category in ("mainboard", "sme"):
            api_body = fetch_text(
                _chittorgarh_api_url(checked_at, category),
                CHITTORGARH,
                accept="application/json",
            )
            subscription_records.extend(parse_chittorgarh_api(api_body))

        alerts = build_alert_records(
            gmp_records,
            subscription_records,
            checked_at.date(),
        )
    except (SourceUnavailableError, SourceLayoutError, DataMatchError) as exc:
        send_telegram_message(token, chat_id, format_diagnostic(exc, checked_at))
        raise

    messages = [format_alert(alert) for alert in alerts]
    if not messages:
        messages.append(format_no_qualifying())
    for message in messages:
        send_telegram_message(token, chat_id, message)
    store.mark_complete(checked_at.date())
    return len(alerts)
