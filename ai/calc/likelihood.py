"""US-405: indicative approval likelihood from LTI, LTV and DTI.

A simple, documented rule, not a model and not a lending decision. Each ratio is compared
with its limit from calc.config:
    at or below 80% of the limit -> full points, at or below the limit -> part,
    above the limit or unknown (income 0) -> 0.
Points: LTI 35 / 20, LTV 35 / 20, DTI 30 / 15 (max 100).
Band: "low" if any limit is broken or score < 40; "high" if score >= 70 and the stressed
DTI is within the limit; otherwise "medium".
"""

from __future__ import annotations

VERSION = "likelihood-v1"
COMFORT = 0.8
HIGH_FROM, LOW_BELOW = 70, 40
NOTE = ("Indicative only: a simple rule-based score from your LTI, LTV and DTI. "
        "It is not a lending decision.")

WEIGHTS = {"LTI": (35, 20), "LTV": (35, 20), "DTI": (30, 15)}  # full, just within the limit


def ratio_points(name: str, value: float | None, limit: float) -> tuple[int, str | None]:
    full, part = WEIGHTS[name]
    if value is None:
        return 0, f"{name} could not be worked out"
    if value <= limit * COMFORT:
        return full, None
    if value <= limit:
        return part, f"{name} is close to the limit ({value:.2f} of {limit:.2f})"
    return 0, f"{name} is above the limit ({value:.2f} of {limit:.2f})"


def approval_likelihood(metrics) -> dict:
    """metrics is calc.metrics.Metrics. Uses only its figures and checks."""
    results = [
        ratio_points("LTI", metrics.lti, metrics.lti_cap),
        ratio_points("LTV", metrics.ltv, metrics.max_ltv),
        ratio_points("DTI", metrics.dti, metrics.max_dti),
    ]
    score = sum(points for points, _ in results)
    reasons = [reason for _, reason in results if reason]

    limit_broken = not (metrics.is_lti_ok() and metrics.is_ltv_ok() and metrics.is_dti_ok())
    stress_ok = metrics.is_stressed_dti_ok()
    if not stress_ok:
        reasons.append("Repayments would be too high if rates rose by 2%")

    if limit_broken or score < LOW_BELOW:
        band = "low"
    elif score >= HIGH_FROM and stress_ok:
        band = "high"
    else:
        band = "medium"

    return {"score": score, "band": band, "indicative": True, "note": NOTE,
            "reasons": reasons, "version": VERSION}