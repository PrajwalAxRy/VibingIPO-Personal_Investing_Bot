from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP

from .errors import DataMatchError
from .models import AlertRecord, GmpRecord, SubscriptionRecord
from .parsers import canonical_company_name

GMP_THRESHOLD = Decimal("25")


def qualifying_ipos(records: list[GmpRecord]) -> list[GmpRecord]:
    return [
        record
        for record in records
        if record.status == "Open" and record.gmp_percentage > GMP_THRESHOLD
    ]


def build_alert_records(
    gmp_records: list[GmpRecord],
    subscription_records: list[SubscriptionRecord],
    check_date: date,
) -> list[AlertRecord]:
    qualifying = [
        record
        for record in qualifying_ipos(gmp_records)
        if record.closing_day == check_date.day
        and record.closing_month == check_date.month
    ]
    index: dict[str, list[SubscriptionRecord]] = defaultdict(list)
    for subscription in subscription_records:
        index[canonical_company_name(subscription.name)].append(subscription)

    alerts: list[AlertRecord] = []
    errors: list[str] = []
    for gmp in qualifying:
        key = canonical_company_name(gmp.name)
        matches = index.get(key, [])
        if len(matches) != 1:
            errors.append(
                f"{gmp.name!r} matched {len(matches)} Chittorgarh subscription rows"
            )
            continue
        subscription = matches[0]
        if (
            subscription.closing_date.day != gmp.closing_day
            or subscription.closing_date.month != gmp.closing_month
        ):
            errors.append(
                f"{gmp.name!r} closing date disagrees between IPO Watch and Chittorgarh"
            )
            continue
        if subscription.closing_date != check_date:
            errors.append(
                f"{gmp.name!r} does not have today's verified closing date"
            )
            continue
        if subscription.retail_times == 0:
            errors.append(
                f"{gmp.name!r} has zero retail subscription, so 100 cannot be divided by it"
            )
            continue
        allotment_percentage = (
            Decimal("100") / subscription.retail_times
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        alerts.append(
            AlertRecord(
                name=gmp.name,
                gmp_amount_text=gmp.gmp_amount_text,
                gmp_percentage=gmp.gmp_percentage,
                closing_date=subscription.closing_date,
                retail_times=subscription.retail_times,
                allotment_percentage=allotment_percentage,
            )
        )

    if errors:
        raise DataMatchError(
            "Chittorgarh subscription data could not be matched safely: "
            + "; ".join(errors)
            + ". No normal market alert was sent; manual code/data review is required."
        )
    return alerts


def _decimal_text(value: Decimal) -> str:
    text = format(value, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def format_alert(alert: AlertRecord, checked_at: datetime) -> str:
    return "\n".join(
        (
            f"IPO name: {alert.name}",
            f"GMP amount: {alert.gmp_amount_text}",
            f"GMP percentage: {_decimal_text(alert.gmp_percentage)}%",
            f"IPO closing date: {alert.closing_date:%d-%b-%Y}",
            f"Retail Individual Investor subscription: {_decimal_text(alert.retail_times)}x",
            f"IPO allotment chance: {_decimal_text(alert.allotment_percentage)}%",
            "Sources: IPO Watch; Chittorgarh",
            f"Check time: {checked_at:%d-%b-%Y %H:%M} IST",
        )
    )


def format_diagnostic(error: Exception, checked_at: datetime) -> str:
    return "\n".join(
        (
            "IPO monitor diagnostic",
            str(error),
            "No normal market alert was sent.",
            f"Check time: {checked_at:%d-%b-%Y %H:%M} IST",
        )
    )
