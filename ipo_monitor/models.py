from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class GmpRecord:
    name: str
    gmp_amount_text: str
    gmp_percentage: Decimal
    closing_day: int
    closing_month: int
    status: str


@dataclass(frozen=True)
class SubscriptionRecord:
    name: str
    retail_times: Decimal
    closing_date: date


@dataclass(frozen=True)
class AlertRecord:
    name: str
    gmp_amount_text: str
    gmp_percentage: Decimal
    closing_date: date
    retail_times: Decimal
    allotment_percentage: Decimal
