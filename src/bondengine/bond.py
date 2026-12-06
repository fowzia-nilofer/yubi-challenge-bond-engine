"""Term sheet model and cash-flow schedule generation."""
import math
from dataclasses import dataclass
from datetime import date

from .daycount import CONVENTIONS, add_months, is_month_end, year_fraction


@dataclass(frozen=True)
class Bond:
    isin: str
    issue: date
    maturity: date
    coupon: float                      # annual rate, 0.08 = 8%
    frequency: int = 2                 # 0 = zero coupon
    day_count: str = "30/360"
    face: float = 100.0
    rating: str = "AAA"
    amortisation: tuple = ()           # ((date, fraction of face repaid), ...)
    step_coupons: tuple = ()           # ((effective date, new rate), ...)
    calls: tuple = ()                  # ((date, price per 100 outstanding), ...)

    def __post_init__(self):
        numbers = [self.coupon, self.face] + [
            v for _, v in self.amortisation + self.step_coupons + self.calls]
        if not all(math.isfinite(v) for v in numbers):
            raise ValueError("numbers must be finite")
        if self.maturity <= self.issue:
            raise ValueError("maturity must be after issue")
        if self.frequency not in (0, 1, 2, 4, 12):
            raise ValueError("frequency must be 0, 1, 2, 4 or 12")
        if self.day_count not in CONVENTIONS:
            raise ValueError(f"unknown day count: {self.day_count}")
        if self.face <= 0 or self.coupon < 0:
            raise ValueError("face must be positive and coupon non-negative")
        if self.frequency == 0 and (self.coupon or self.amortisation or self.step_coupons):
            raise ValueError("zero coupon bond cannot have coupons or amortisation")
        if any(f <= 0 for _, f in self.amortisation) or sum(f for _, f in self.amortisation) > 1 + 1e-12:
            raise ValueError("amortisation fractions must be positive and total at most 1")
        dates = set(schedule(self)[1:])
        for d, _ in self.amortisation + self.step_coupons + self.calls:
            if d not in dates:
                raise ValueError(f"{d} is not a coupon date")


@dataclass(frozen=True)
class CashFlow:
    start: date
    end: date
    interest: float
    principal: float
    outstanding: float  # balance during the period
    rate: float

    @property
    def total(self) -> float:
        return self.interest + self.principal


def schedule(bond: Bond) -> list:
    """Period boundaries, generated backwards from maturity. First item is the
    quasi coupon date on or before issue."""
    if bond.frequency == 0:
        return [bond.issue, bond.maturity]
    step, eom = 12 // bond.frequency, is_month_end(bond.maturity)
    dates, i = [bond.maturity], 1
    while dates[-1] > bond.issue:
        # always offset from maturity, so short months do not cause drift
        dates.append(add_months(bond.maturity, -step * i, eom))
        i += 1
    return dates[::-1]


def cash_flows(bond: Bond) -> list:
    dates = schedule(bond)
    repay, steps = dict(bond.amortisation), sorted(bond.step_coupons)
    outstanding, rate, flows = bond.face, bond.coupon, []
    for start, end in zip(dates, dates[1:]):
        for effective, new_rate in steps:
            if effective <= start:
                rate = new_rate
        interest = 0.0
        if bond.frequency:
            accrual_start = max(start, bond.issue)  # short first coupon
            interest = outstanding * rate * year_fraction(
                accrual_start, end, bond.day_count, start, end, bond.frequency)
        if end == bond.maturity:
            principal = outstanding
        else:
            principal = min(outstanding, bond.face * repay.get(end, 0.0))
        flows.append(CashFlow(start, end, interest, principal, outstanding, rate))
        outstanding -= principal
        if outstanding <= 1e-9:
            break
    return flows
