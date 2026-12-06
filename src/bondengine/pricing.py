"""Price, yield and risk. All prices are per bond (same units as face).

Yields are compounded `frequency` times a year (annually for zero coupon).
Time is measured in coupon periods (street convention); zero coupon bonds use
ACT/365F years.
"""
import math
from dataclasses import dataclass
from datetime import date

from .bond import Bond, cash_flows
from .daycount import days_30_360, year_fraction


@dataclass(frozen=True)
class Valuation:
    clean: float
    dirty: float
    accrued: float
    modified_duration: float
    convexity: float
    dv01: float


def accrued_interest(bond: Bond, settle: date, flows=None) -> float:
    for cf in flows or cash_flows(bond):
        if cf.start <= settle < cf.end:
            start = max(cf.start, bond.issue)
            if not bond.frequency or settle <= start:
                return 0.0
            return cf.outstanding * cf.rate * year_fraction(
                start, settle, bond.day_count, cf.start, cf.end, bond.frequency)
    return 0.0


def timed_flows(bond: Bond, settle: date, flows=None) -> list:
    """[(time in years, amount)] for flows paid strictly after settlement."""
    if not bond.issue <= settle < bond.maturity:
        raise ValueError("settlement must be on/after issue and before maturity")
    live = [c for c in flows or cash_flows(bond) if c.end > settle]
    if not live:
        raise ValueError("no cash flows remain after settlement")
    if not bond.frequency:
        return [((live[0].end - settle).days / 365, live[0].total)]
    first = live[0]
    if bond.day_count == "30/360":
        used, length = days_30_360(first.start, settle), 360 / bond.frequency
    else:
        used, length = (settle - first.start).days, (first.end - first.start).days
    stub = max(0.0, 1 - used / length)
    return [((stub + i) / bond.frequency, c.total) for i, c in enumerate(live)]


def pv_and_derivatives(times: list, y: float, m: int):
    """Present value and its first and second derivatives with respect to yield."""
    if not math.isfinite(y):
        raise ValueError("yield must be finite")
    base = 1 + y / m
    if base <= 0:
        raise ValueError("yield too negative")
    pv = d1 = d2 = 0.0
    for t, amount in times:
        v = amount * base ** (-m * t)
        pv += v
        d1 -= t * v / base
        d2 += t * (t + 1 / m) * v / base ** 2
    return pv, d1, d2


def price(bond: Bond, settle: date, ytm: float) -> Valuation:
    flows = cash_flows(bond)
    dirty, d1, d2 = pv_and_derivatives(
        timed_flows(bond, settle, flows), ytm, bond.frequency or 1)
    accrued = accrued_interest(bond, settle, flows)
    return Valuation(dirty - accrued, dirty, accrued,
                     -d1 / dirty, d2 / dirty, -d1 * 1e-4)


def solve_yield(times: list, dirty: float, m: int) -> float:
    """Newton iteration, falling back to bisection if a step leaves the bracket.
    PV is strictly decreasing in yield, so the root is unique."""
    if dirty <= 0:
        raise ValueError("price must be positive")
    lo, hi = -0.5, 10.0
    if not pv_and_derivatives(times, hi, m)[0] <= dirty <= pv_and_derivatives(times, lo, m)[0]:
        raise ValueError("price implies a yield outside [-50%, 1000%]")
    y = 0.08
    for _ in range(200):
        pv, d1, _ = pv_and_derivatives(times, y, m)
        error = pv - dirty
        if abs(error) <= 1e-10 * dirty:
            return y
        lo, hi = (y, hi) if error > 0 else (lo, y)
        step = y - error / d1 if d1 else lo
        y = step if lo < step < hi else (lo + hi) / 2
    raise ArithmeticError("yield solver did not converge")


def yield_to_maturity(bond: Bond, settle: date, clean: float) -> float:
    flows = cash_flows(bond)
    return solve_yield(timed_flows(bond, settle, flows),
                       clean + accrued_interest(bond, settle, flows),
                       bond.frequency or 1)


def yield_to_worst(bond: Bond, settle: date, clean: float):
    """Lowest of yield to maturity and yield to each future call date."""
    flows = cash_flows(bond)
    dirty = clean + accrued_interest(bond, settle, flows)
    times, m = timed_flows(bond, settle, flows), bond.frequency or 1
    best = (solve_yield(times, dirty, m), bond.maturity)
    live = [c for c in flows if c.end > settle]
    for call_date, call_price in bond.calls:
        for i, cf in enumerate(live):
            if cf.end == call_date and call_date < bond.maturity:
                redeem = cf.interest + cf.principal + \
                    (cf.outstanding - cf.principal) * call_price / 100
                y = solve_yield(times[:i] + [(times[i][0], redeem)], dirty, m)
                best = min(best, (y, call_date))
    return best
