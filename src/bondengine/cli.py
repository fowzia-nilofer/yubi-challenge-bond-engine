"""python -m bondengine.cli --data data"""
import argparse
import csv
import json
from datetime import date
from pathlib import Path

from .bond import Bond
from .market import (Market, fit_demand, price_elasticity, rating_scenarios,
                     spread_ladder)
from .pricing import price, yield_to_worst


def parse_bond(raw: dict) -> Bond:
    raw = dict(raw)
    for key in ("issue", "maturity"):
        raw[key] = date.fromisoformat(raw[key])
    for key in ("amortisation", "step_coupons", "calls"):
        raw[key] = tuple((date.fromisoformat(d), v) for d, v in raw.get(key, []))
    return Bond(**raw)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Bond pricing engine")
    ap.add_argument("--data", default="data", type=Path)
    ap.add_argument("--settle", default="2026-12-07", type=date.fromisoformat)
    args = ap.parse_args(argv)

    market = Market.load(args.data / "market.json")
    raw_bonds = json.loads((args.data / "bonds.json").read_text())
    with open(args.data / "demand.csv") as f:
        obs = [(float(r["spread_bps"]), float(r["quantity"])) for r in csv.DictReader(f)]
    _, b, r2 = fit_demand(obs)

    print(f"Settlement {args.settle}")
    print(f"{'ISIN':<10}{'Rating':>7}{'Yield%':>8}{'Clean':>10}{'Accrued':>9}"
          f"{'ModDur':>8}{'Convex':>8}{'DV01':>8}{'YTW%':>7}{'Elast':>8}")
    priced, errors = [], 0
    for raw in raw_bonds:
        try:
            bond = parse_bond(raw)
            y = market.yield_for(bond, args.settle)
            v = price(bond, args.settle, y)
            ytw, _ = yield_to_worst(bond, args.settle, v.clean)
        except (ValueError, TypeError, KeyError, ArithmeticError) as e:
            errors += 1
            print(f"{raw.get('isin', '?'):<10} REJECTED: {e}")
            continue
        priced.append((bond, y))
        print(f"{bond.isin:<10}{bond.rating:>7}{y * 100:>8.3f}{v.clean:>10.4f}"
              f"{v.accrued:>9.4f}{v.modified_duration:>8.3f}{v.convexity:>8.2f}"
              f"{v.dv01:>8.4f}{ytw * 100:>7.3f}"
              f"{price_elasticity(b, v.modified_duration):>8.1f}")

    if priced:
        bond, y = priced[0]
        print(f"\nRating changes for {bond.isin}")
        for label, rating, p, change in rating_scenarios(bond, args.settle, market):
            print(f"  {label:<10}{rating:<5} clean {p:9.4f}  change {change:+.4f}")
        print(f"\nSpread shocks for {bond.isin} (full reprice vs duration+convexity)")
        for bps, full, approx in spread_ladder(bond, args.settle, y):
            print(f"  {bps:+5d} bps  {full:+9.4f}  {approx:+9.4f}")
    print(f"\nDemand fit: {b * 100:.3f}% per bp, R^2 {r2:.3f} (synthetic data)")
    print(f"Priced {len(priced)}, rejected {errors}")
    return 0 if priced else 1


if __name__ == "__main__":
    raise SystemExit(main())
