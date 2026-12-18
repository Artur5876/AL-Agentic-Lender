# Demo figures: Aoife Byrne, AL-2026-0117 (demo on 4 Jan 2027)

What the live demo shows for Aoife, screen by screen. Every value below was read from the
running API (or the calculation module in `ai/calc/`) on **18 Dec 2026**, on the local Docker
stack built from `develop` @ `808af83` and seeded with `scripts/seed_emulator.py` (without
`--chain`). Valuation model: **`gbr-2`** (trained on real 2024 listings, since 14 Dec 2026).
No figure here was typed in by hand.

The application (synthetic seed data): Cork, semi-detached, 110 m², 3 bedrooms, BER B2,
asking price €395,000; gross income €95,000, monthly debts €300, deposit €95,000,
loan €300,000 over 30 years. Status in the seed: `ai_deliberated`.

| Screen | What it shows | Value | Comes from |
|---|---|---|---|
| M-02 Property checker (mobile) | Valuation | €342,000 (range €230,000–€484,000), `isStub: false` | `POST /valuations` (Cork, 110 m², 3 bed, semi-detached, B2), `modelVersion: "gbr-2"` |
| W-03 Loan file, "Asking price vs ML valuation" (web) | Price check | Asking €395,000 vs estimate €342,000: +€53,000, +15.5%, **over-valued** (flag above 10%) | `GET /applications/AL-2026-0117` (`property.askingPrice`, `valuation.estimate`); rule in `web/src/valuation.ts`, the same as `price_vs_valuation` in `ai/calc/metrics.py` (`differencePct: 0.155`, `overValued: true`) |
| W-06 Rate shock simulator (web), 0 bps | Repayment, DTI | €1,432.25 a month, DTI 21.9% | `POST /stress-test` as underwriter (`monthlyRepayment: 1432.25`, `dti: 0.2188`) |
| W-06 Rate shock simulator (web), +200 bps | Repayment, DTI | €1,798.65 a month, DTI 26.5% (limit 40%, no breach) | `POST /stress-test` (`monthlyRepayment: 1798.65`, `dti: 0.2651`) |
| W-02 queue → approve; figures on W-03 and in the audit pack | LTV, LTI, DTI at approval | LTV 87.7% (under the 90% limit, so no reason is asked), LTI 3.16x, DTI 21.9%, stress-tested DTI 26.5%, repayment €1,432.25; all four checks pass | `GET /applications/AL-2026-0117` → `metrics` (`ltv: 0.8772`, `lti: 3.1579`, `dti: 0.2188`, `stressedDti: 0.2651`), written by the calculation module (`compute_metrics`) |

Show the rate shock **before** approving Aoife: approving her changes her status and her row in
the simulator. Re-seed to go back to the state above.

**Before the demo:** re-check with `backend/.venv/bin/python scripts/seed_emulator.py --check-only`
(Aoife must show estimate 342,000, loan 300,000, story ok) and `POST /stress-test` as
`rachel@example.com`. If the valuation model changes, these figures change: update this page
from the API, never by hand.
