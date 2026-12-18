"""Portfolio stress test (US-241, backend for W-06).

For every open application (status not declined or closed), recompute the monthly repayment
and DTI from the stored financials with the calculation module at +0, +100, +200 and +300
bps, and count how many go over the module's DTI limit. Writes nothing, no LLM, no chain.

All repayment and DTI figures come from integrations.shocked_metrics (ai/calc). The only
arithmetic here is counting and averaging those figures for the summary rows.
"""

from __future__ import annotations

from datetime import datetime

from . import integrations
from .lifecycle import Status

SHOCKS_BPS = (0, 100, 200, 300)
EXCLUDED = frozenset({Status.DECLINED.value, Status.CLOSED.value})


def _average(values: list[float], digits: int) -> float | None:
    return round(sum(values) / len(values), digits) if values else None


def run_stress_test(applications: list[dict], now: datetime) -> dict:
    limit = integrations.max_dti()
    rows = []
    for app in sorted(applications, key=lambda a: a["id"]):
        if app.get("status") in EXCLUDED:
            continue
        results = []
        for shock in SHOCKS_BPS:
            m = integrations.shocked_metrics(app, shock)
            dti = m["dti"]
            results.append({
                "shockBps": shock,
                "monthlyRepayment": m["monthlyRepayment"],
                "dti": dti,
                # the calc module's own check (dti <= max_dti); no DTI -> not a breach
                "breach": dti is not None and not m["checks"]["dtiOk"],
            })
        rows.append({"applicationId": app["id"], "status": app["status"], "results": results})

    scenarios = []
    for i, shock in enumerate(SHOCKS_BPS):
        at_shock = [row["results"][i] for row in rows]
        dtis = [r["dti"] for r in at_shock if r["dti"] is not None]
        scenarios.append({
            "shockBps": shock,
            "breaches": sum(r["breach"] for r in at_shock),
            "dtiUnavailable": len(at_shock) - len(dtis),
            "averageDti": _average(dtis, 4),
            "averageMonthlyRepayment": _average([r["monthlyRepayment"] for r in at_shock], 2),
        })

    return {
        "dtiLimit": limit,
        "checkedAt": now,
        "applicationCount": len(rows),
        "scenarios": scenarios,
        "applications": rows,
    }
