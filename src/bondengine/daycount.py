"""Day-count conventions."""
from calendar import monthrange
from datetime import date

CONVENTIONS = ("30/360", "ACT/365F", "ACT/360", "ACT/ACT")


def days_30_360(a: date, b: date) -> int:
    """US bond basis (ISDA 30/360)."""
    d1 = min(a.day, 30)
    d2 = 30 if b.day == 31 and d1 == 30 else b.day
    return 360 * (b.year - a.year) + 30 * (b.month - a.month) + d2 - d1


def year_fraction(a: date, b: date, convention: str,
                  period_start: date, period_end: date, freq: int) -> float:
    """Year fraction from a to b, where [a, b] lies inside one coupon period."""
    if convention == "30/360":
        return days_30_360(a, b) / 360
    if convention == "ACT/365F":
        return (b - a).days / 365
    if convention == "ACT/360":
        return (b - a).days / 360
    if convention == "ACT/ACT":  # ICMA
        return (b - a).days / ((period_end - period_start).days * freq)
    raise ValueError(f"unknown day count: {convention}")


def is_month_end(d: date) -> bool:
    return d.day == monthrange(d.year, d.month)[1]


def add_months(d: date, months: int, end_of_month: bool) -> date:
    y, m = divmod(d.year * 12 + d.month - 1 + months, 12)
    last = monthrange(y, m + 1)[1]
    return date(y, m + 1, last if end_of_month else min(d.day, last))
