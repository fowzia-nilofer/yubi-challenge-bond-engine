# Bond Pricing Engine (Problem 1)

## Run
    make run
Without make (for example on Windows):

    docker build -t bond-engine . && docker run --rm bond-engine

This runs the tests, prices the sample bonds and prints a benchmark.

## Run without Docker (Python 3.13)
    python -m venv .venv
    source .venv/bin/activate      # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    python -m pytest -q
    export PYTHONPATH=src          # Windows PowerShell: $env:PYTHONPATH="src"
    python -m bondengine.cli --data data --settle 2026-12-07

## Execution flow
    data/*.json, *.csv -> cli.py -> bond.py (validate, cash flows; uses daycount.py)
                                 -> pricing.py (price, yield, risk)
                                 -> market.py (curve, ratings, spreads, demand)

## Input format
- `bonds.json`: isin, issue, maturity, coupon (0.08 = 8%), optional frequency, day_count,
  face, rating, amortisation, step_coupons, calls. Dates are YYYY-MM-DD.
- `market.json`: curve `[years, rate]`, and rating spreads in bps, best rating first.
- `demand.csv`: spread_bps, quantity.

All sample data is made up for demonstration.
