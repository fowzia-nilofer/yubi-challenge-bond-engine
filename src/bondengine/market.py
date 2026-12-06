"""Market data, spread sensitivity and demand elasticity."""
import json
import math
from datetime import date

from .bond import Bond
from .pricing import price


class Market:
    def __init__(self, curve: list, spreads_bps: dict):
        """curve: [(tenor years, rate)]; spreads_bps: best rating first."""
        if not curve or not spreads_bps:
            raise ValueError("curve and spreads are required")
        self.curve = sorted(curve)
        self.spreads = dict(spreads_bps)
        self.ratings = list(spreads_bps)

    @classmethod
    def load(cls, path):
        with open(path) as f:
            raw = json.load(f)
        return cls([tuple(p) for p in raw["curve"]], raw["spreads_bps"])

    def base_rate(self, years: float) -> float:
        """Linear interpolation, flat beyond the end points."""
        pts = self.curve
        if years <= pts[0][0]:
            return pts[0][1]
        for (t0, r0), (t1, r1) in zip(pts, pts[1:]):
            if years <= t1:
                return r0 + (r1 - r0) * (years - t0) / (t1 - t0)
        return pts[-1][1]

    def yield_for(self, bond: Bond, settle: date, rating=None) -> float:
        """Curve rate at final maturity plus rating spread (a simplification:
        one yield discounts every flow)."""
        rating = rating or bond.rating
        if rating not in self.spreads:
            raise ValueError(f"no spread for rating {rating}")
        years = (bond.maturity - settle).days / 365
        return self.base_rate(years) + self.spreads[rating] / 1e4


def rating_scenarios(bond: Bond, settle: date, market: Market) -> list:
    """Price impact of moving up or down one rating."""
    i = market.ratings.index(bond.rating)
    base = price(bond, settle, market.yield_for(bond, settle)).clean
    out = []
    for label, j in (("upgrade", i - 1), ("downgrade", i + 1)):
        if 0 <= j < len(market.ratings):
            r = market.ratings[j]
            p = price(bond, settle, market.yield_for(bond, settle, r)).clean
            out.append((label, r, p, p - base))
    return out


def spread_ladder(bond: Bond, settle: date, ytm: float,
                  shocks_bps=(-100, -50, -10, 10, 50, 100)) -> list:
    """Full revaluation against the duration + convexity estimate."""
    v = price(bond, settle, ytm)
    rows = []
    for bps in shocks_bps:
        dy = bps / 1e4
        full = price(bond, settle, ytm + dy).dirty - v.dirty
        approx = v.dirty * (-v.modified_duration * dy + 0.5 * v.convexity * dy * dy)
        rows.append((bps, full, approx))
    return rows


def fit_demand(observations: list):
    """OLS fit of ln(quantity) = a + b * spread_bps.

    b is the semi-elasticity: fractional change in demand per 1 bp of extra
    spread offered to investors. Returns (a, b, r_squared)."""
    if len({s for s, _ in observations}) < 2 or any(q <= 0 for _, q in observations):
        raise ValueError("need two distinct spreads and positive quantities")
    xs = [s for s, _ in observations]
    ys = [math.log(q) for _, q in observations]
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)
    a = my - b * mx
    total = sum((y - my) ** 2 for y in ys)
    residual = sum((y - a - b * x) ** 2 for x, y in zip(xs, ys))
    return a, b, 1 - residual / total if total else 1.0


def price_elasticity(b: float, modified_duration: float) -> float:
    """% change in demand per 1% change in price. A higher price means a lower
    yield: d spread_bps / d ln(price) = -10000 / duration."""
    if modified_duration <= 0:
        raise ValueError("duration must be positive")
    return -b * 1e4 / modified_duration
