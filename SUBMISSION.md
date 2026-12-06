# Submission Header: Problem 1 - High-Precision Bond Pricing Engine

Candidate Name: Fowzia Nilofer

Institution & Roll Identifier: Vellore Institute of Technology, Chennai | 23BCE5127

GitHub Repository Link: https://github.com/fowzia-nilofer/yubi-challenge-bond-engine

Target Commit Hash: de3330e81487215771af8f7ba4509bd61beb4544

## 1. Problem Definition
Given a term sheet and market data, return the same price, accrued interest, yield and risk every time, correctly applying coupon, day-count and redemption conventions, and show how rating, spread and demand affect price.

## 2. Solution Approach with Use Case
1. A desk user describes bonds, a curve, rating spreads and demand observations in files.
2. The engine validates each term sheet; a bad one is rejected with a reason and the rest still price.
3. It builds cash flows, prices them, and reports yield, duration, convexity, DV01, yield to worst and demand elasticity.
4. It shows rating-change and spread-shock impacts.

Trade-offs: Python with the standard library for clarity and reproducibility, at the cost of speed. Floating point rather than Decimal, since discounting uses fractional powers; results are deterministic on the same platform but are not exact decimal arithmetic.

## 3. User Interface
Command line table. No GUI: the consumer is a desk script or pipeline.

## 4. System Architecture and Technical Approach
Dirty price = sum of CF_i x (1 + y/m)^(-m t_i); clean = dirty - accrued. t_i counts coupon periods, including a fractional first period. Zero coupon bonds compound annually on ACT/365F.

Modified duration = -P'/P, convexity = P''/P, DV01 = -P' x 0.0001, all analytic.

Yield: Newton iteration inside a bisection bracket. Price falls strictly as yield rises, so the root is unique; the bracket stops Newton diverging.

Discount yield = interpolated curve rate at maturity + rating spread.

Demand: ln Q = a + b x spread, fitted by least squares. Price elasticity = -b x 10000 / modified duration.

Data structures: immutable dataclasses and lists. Each valuation is O(number of cash flows), with no shared state.

## 5. Invariants, Concurrency and Edge Conditions
Tested invariants:
- Price strictly decreases with yield.
- Dirty = clean + accrued.
- Price to yield round trip within 1e-7.
- Analytic DV01 matches finite difference.
- Repeated pricing gives identical results.

The first four are checked on 300 seeded random bonds. Edge cases: month-end schedules, 30/360 month ends, amortisation, step-ups, calls, invalid term sheets, settlement outside the bond's life, impossible prices, NaN and infinity. The engine is single threaded.

## 6. Empirical Benchmarks
Python 3.12.10, Windows AMD64, Intel Core i3-7020U @ 2.30GHz (2 cores), single thread, 5,000 calls each, semi-annual bond, run in a quiet session.

| Operation | p50 | p99 |
|---|---|---|
| Price, 5 years | 249 us | 2,719 us |
| Yield, 5 years | 173 us | 433 us |
| Price, 30 years | 705 us | 1,753 us |
| Yield, 30 years | 1,105 us | 3,009 us |

p99 values on Windows are noisy because the operating system interrupts the process. Market and demand data are synthetic, so the demand fit shows the method, not real investor behaviour.

## 7. Trade-offs and Scalability Limits
Limitations:
- One yield discounts all flows; there is no bootstrapped zero curve.
- No holiday calendars, business-day adjustment, ex-dividend periods or long first coupons.
- Yield to worst ignores option value; puts are not supported.
- Strict 30/360 on month-end schedules can give unequal coupons (Feb/Aug).
- Spreads are inputs, not calibrated.

Bottleneck: the pure Python loop over cash flows, and schedules rebuilt on every call (also during yield to worst and rating scenarios). At 10x load: cache schedules per bond, then price across processes (valuations are independent), then vectorise or move the inner loop to compiled code. None of these is implemented or measured.

## 8. AI Assistance Audit Log
Tool: Claude (Anthropic) generated the initial code, tests and this draft.

Flaw found: the first version accepted NaN and infinite coupon, face and yield, returning `nan` prices without any error. Diagnosis: comparisons with NaN are always false, so checks such as `coupon < 0` passed. Fix: explicit `math.isfinite` validation, with a regression test.
