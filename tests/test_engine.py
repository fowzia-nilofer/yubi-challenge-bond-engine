import math
import random
from datetime import date

import pytest

from bondengine.bond import Bond, cash_flows, schedule
from bondengine.cli import main
from bondengine.daycount import days_30_360
from bondengine.market import (Market, fit_demand, price_elasticity,
                               rating_scenarios, spread_ladder)
from bondengine.pricing import (accrued_interest, price, yield_to_maturity,
                                yield_to_worst)

ISSUE, END = date(2025, 1, 15), date(2030, 1, 15)


def bond(**kw):
    args = dict(isin="T", issue=ISSUE, maturity=END, coupon=0.08)
    args.update(kw)
    return Bond(**args)


def random_bond(rng):
    issue = date(rng.randint(2018, 2025), rng.randint(1, 12), rng.randint(1, 28))
    return Bond("R", issue, issue.replace(year=issue.year + rng.randint(3, 25)),
                rng.uniform(0, 0.15), rng.choice([1, 2, 4, 12]),
                rng.choice(["30/360", "ACT/365F", "ACT/360", "ACT/ACT"]))


def test_par_bond_prices_at_par():
    assert price(bond(), ISSUE, 0.08).clean == pytest.approx(100, abs=1e-9)


def test_matches_closed_form_annuity():
    v = price(bond(), ISSUE, 0.10)
    expected = 4 * (1 - 1.05 ** -10) / 0.05 + 100 * 1.05 ** -10
    assert v.dirty == pytest.approx(expected, abs=1e-9)


def test_zero_coupon():
    z = bond(coupon=0.0, frequency=0)
    years = (END - ISSUE).days / 365
    assert price(z, ISSUE, 0.07).dirty == pytest.approx(100 / 1.07 ** years)


def test_30_360_month_ends():
    assert days_30_360(date(2025, 1, 31), date(2025, 3, 31)) == 60
    assert days_30_360(date(2025, 1, 30), date(2025, 2, 28)) == 28


def test_end_of_month_schedule_does_not_drift():
    b = bond(issue=date(2024, 8, 31), maturity=date(2027, 8, 31))
    assert schedule(b)[1:4] == [date(2025, 2, 28), date(2025, 8, 31), date(2026, 2, 28)]


def test_accrued_resets_on_coupon_date():
    assert accrued_interest(bond(), date(2025, 7, 15)) == 0
    assert accrued_interest(bond(), date(2025, 4, 15)) == pytest.approx(2.0)


def test_amortisation_repays_exactly_face():
    b = bond(amortisation=((date(2028, 1, 15), 0.3), (date(2029, 1, 15), 0.3)))
    flows = cash_flows(b)
    assert sum(f.principal for f in flows) == pytest.approx(100)
    assert flows[-1].principal == pytest.approx(40)


def test_step_up_applies_from_effective_date():
    b = bond(step_coupons=((date(2028, 1, 15), 0.09),))
    rates = {f.start: f.rate for f in cash_flows(b)}
    assert rates[date(2027, 7, 15)] == 0.08 and rates[date(2028, 1, 15)] == 0.09


@pytest.mark.parametrize("seed", range(300))
def test_invariants_on_random_bonds(seed):
    rng = random.Random(seed)
    b = random_bond(rng)
    settle = date.fromordinal(rng.randint(b.issue.toordinal(), b.maturity.toordinal() - 40))
    y = rng.uniform(0.001, 0.30)
    v = price(b, settle, y)
    assert v.dirty == pytest.approx(v.clean + v.accrued)
    assert price(b, settle, y + 0.001).dirty < v.dirty          # monotonic
    assert v.convexity > 0 and v.dv01 > 0
    assert yield_to_maturity(b, settle, v.clean) == pytest.approx(y, abs=1e-7)
    up, down = price(b, settle, y + 1e-4).dirty, price(b, settle, y - 1e-4).dirty
    assert v.dv01 == pytest.approx((down - up) / 2, rel=1e-4)


def test_deterministic():
    assert price(bond(), date(2026, 3, 3), 0.09) == price(bond(), date(2026, 3, 3), 0.09)


def test_yield_to_worst_picks_call_for_premium_bond():
    call = date(2027, 1, 15)
    b = bond(calls=((call, 100.0),))
    y, when = yield_to_worst(b, ISSUE, 108.0)
    assert when == call and y < yield_to_maturity(b, ISSUE, 108.0)


@pytest.mark.parametrize("kw", [
    {"maturity": ISSUE}, {"frequency": 3}, {"day_count": "x"}, {"face": 0},
    {"coupon": -0.01}, {"amortisation": ((date(2026, 2, 1), 0.5),)},
    {"amortisation": ((date(2026, 1, 15), 1.5),)},
])
def test_bad_term_sheets_rejected(kw):
    with pytest.raises(ValueError):
        bond(**kw)


@pytest.mark.parametrize("settle", [date(2024, 1, 1), END])
def test_bad_settlement_rejected(settle):
    with pytest.raises(ValueError):
        price(bond(), settle, 0.08)


@pytest.mark.parametrize("clean", [0, -5, 1e9])
def test_impossible_price_rejected(clean):
    with pytest.raises(ValueError):
        yield_to_maturity(bond(), ISSUE, clean)


MARKET = Market([(1, 0.06), (10, 0.07)], {"AAA": 50, "AA": 100, "A": 200})


def test_curve_interpolation_and_rating_direction():
    assert MARKET.base_rate(5.5) == pytest.approx(0.065)
    moves = {m[0]: m[3] for m in rating_scenarios(bond(rating="AA"), ISSUE, MARKET)}
    assert moves["upgrade"] > 0 > moves["downgrade"]


def test_duration_convexity_close_for_small_shock():
    for bps, full, approx in spread_ladder(bond(), ISSUE, 0.08, (-10, 10)):
        assert full == pytest.approx(approx, abs=1e-4)


def test_demand_fit_recovers_known_parameters():
    data = [(s, 50 * math.exp(0.006 * s)) for s in (50, 100, 150, 200)]
    a, b, r2 = fit_demand(data)
    assert (math.exp(a), b, r2) == pytest.approx((50, 0.006, 1))
    assert price_elasticity(b, 4.0) == pytest.approx(-15)


def test_cli_runs_on_sample_data(capsys):
    assert main(["--data", "data"]) == 0
    assert "Priced 5, rejected 1" in capsys.readouterr().out


@pytest.mark.parametrize("bad", [float("nan"), float("inf")])
def test_non_finite_inputs_rejected(bad):
    for make in (lambda: bond(coupon=bad), lambda: bond(face=bad),
                 lambda: price(bond(), ISSUE, bad)):
        with pytest.raises(ValueError):
            make()
