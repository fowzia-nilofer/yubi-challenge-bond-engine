"""Single-thread latency of price() and yield_to_maturity()."""
import platform
import statistics
import time
from datetime import date

from bondengine.bond import Bond
from bondengine.pricing import price, yield_to_maturity

SETTLE = date(2026, 12, 7)


def run(label, fn, n=5000):
    samples = []
    for _ in range(n):
        t = time.perf_counter_ns()
        fn()
        samples.append((time.perf_counter_ns() - t) / 1000)
    q = statistics.quantiles(samples, n=100)
    print(f"{label:<18} p50 {q[49]:8.1f} us  p99 {q[98]:8.1f} us  "
          f"{1e6 / statistics.fmean(samples):9.0f} /s")


print(f"Python {platform.python_version()} on {platform.system()} {platform.machine()}")
for years in (5, 30):
    b = Bond("B", date(2025, 1, 15), date(2025 + years, 1, 15), 0.08)
    clean = price(b, SETTLE, 0.09).clean
    run(f"price {years}y", lambda: price(b, SETTLE, 0.09))
    run(f"yield {years}y", lambda: yield_to_maturity(b, SETTLE, clean))
