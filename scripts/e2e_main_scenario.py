"""US-605: end-to-end test of the main scenario against the LOCAL stack.

Borrower applies -> AI committee decides -> underwriter approves -> loan note minted
-> audit hash checked (and a changed record is caught). Writes a report to docs/e2e/.

Needs: docker compose up --build, then scripts/seed_emulator.py (demo users).
    python scripts/e2e_main_scenario.py            # any committee (stub is fine)
    python scripts/e2e_main_scenario.py --agents   # require the real AI agents
Only talks to localhost and the demo emulator project.
"""

from __future__ import annotations

import argparse
import subprocess
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
API = "http://localhost:8000"
SIGN_IN = ("http://localhost:9099/identitytoolkit.googleapis.com/v1/"
           "accounts:signInWithPassword?key=any")
FIRESTORE = "http://localhost:8080/v1/projects/demo-al-group11/databases/(default)/documents"
OWNER = {"Authorization": "Bearer owner"}  # emulator admin, skips the rules
PASSWORD = "al-demo-pass"  # emulator-only demo password
BORROWER, UNDERWRITER = "aoife@example.com", "rachel@example.com"
DECISIONS = {"approve", "conditionally_approve", "decline"}
PROPERTY = {"county": "Cork", "floorAreaM2": 110, "bedrooms": 3,
            "propertyType": "semi_detached", "ber": "B2"}


class StepFailed(AssertionError):
    pass


def check(condition: bool, message: str) -> None:
    if not condition:
        raise StepFailed(message)


def expect(response: httpx.Response, status: int, what: str) -> dict:
    check(response.status_code == status,
          f"{what}: expected {status}, got {response.status_code} {response.text[:300]}")
    return response.json()


def sign_in(client: httpx.Client, email: str) -> dict:
    data = expect(client.post(SIGN_IN, json={"email": email, "password": PASSWORD,
                                             "returnSecureToken": True}), 200, f"sign in {email}")
    return {"Authorization": f"Bearer {data['idToken']}"}


def application_body(estimate: float, valuation_id: str) -> dict:
    price = int(round(estimate, -3))
    deposit = int(round(price * 0.2))
    loan = price - deposit
    return {
        "buyerType": "first_time",
        "financials": {"grossAnnualIncome": int(round(loan / 3.5, -3)) + 1000,
                       "monthlyDebts": 200, "deposit": deposit, "loanAmount": loan,
                       "termYears": 30},
        "property": {**PROPERTY, "askingPrice": price},
        "valuationId": valuation_id,
    }


def step_stack_is_up(ctx):
    c = ctx["client"]
    expect(c.get(f"{API}/health"), 200, "GET /health")
    ctx["borrower"] = sign_in(c, BORROWER)
    ctx["underwriter"] = sign_in(c, UNDERWRITER)
    return "API healthy, borrower and underwriter signed in"


def step_valuation(ctx):
    v = expect(ctx["client"].post(f"{API}/valuations", json=PROPERTY, headers=ctx["borrower"]),
               201, "POST /valuations")
    ctx["body"] = application_body(v["estimate"], v["valuationId"])
    return f"estimate {v['estimate']:,.0f} ({v['modelVersion']}, isStub {v['isStub']})"


def step_borrower_applies(ctx):
    app = expect(ctx["client"].post(f"{API}/applications", json=ctx["body"],
                                    headers=ctx["borrower"]), 201, "POST /applications")
    check(app["status"] == "applied", f"status {app['status']!r}, expected 'applied'")
    ctx["id"] = app["id"]
    return f"{app['id']} applied, LTV {app['metrics']['ltv']}, LTI {app['metrics']['lti']}"


def step_ai_decides(ctx):
    c, app_id = ctx["client"], ctx["id"]
    deadline = time.monotonic() + ctx["timeout"]
    while True:
        app = expect(c.get(f"{API}/applications/{app_id}", headers=ctx["borrower"]), 200,
                     "GET /applications/{id}")
        if app["status"] != "applied":
            break
        check(time.monotonic() < deadline,
              f"still 'applied' after {ctx['timeout']:.0f}s: see `docker compose logs api`")
        time.sleep(1)
    check(app["status"] == "ai_deliberated", f"status {app['status']!r}")
    decision = (app.get("aiRecommendation") or {}).get("decision")
    check(decision in DECISIONS, f"aiRecommendation.decision is {decision!r}")

    delib = expect(c.get(f"{FIRESTORE}/deliberations/{app_id}", headers=OWNER), 200,
                   "Firestore deliberation")
    is_stub = delib["fields"]["isStub"]["booleanValue"]
    steps = expect(c.get(f"{FIRESTORE}/deliberations/{app_id}/steps", headers=OWNER), 200,
                   "Firestore steps").get("documents", [])
    check(len(steps) == 4, f"{len(steps)} committee steps stored, expected 4")
    if ctx["agents"]:
        check(not is_stub, "the stub committee ran; set AL_COMMITTEE_MODE=agents")
    models = ", ".join(s["fields"]["model"]["stringValue"] for s in steps)
    ctx["committee"] = f"{'stub' if is_stub else 'AI agents'} ({models})"
    return f"decision {decision}, committee: {ctx['committee']}"


def step_underwriter_approves(ctx):
    app = expect(ctx["client"].post(
        f"{API}/applications/{ctx['id']}/status",
        json={"to": "underwriter_approved", "reason": "E2E test (US-605)"},
        headers=ctx["underwriter"]), 200, "approve")
    check(app["status"] == "underwriter_approved", f"status {app['status']!r}")
    note = app.get("loanNote") or {}
    for field in ("tokenId", "txHash", "auditHash", "auditTxHash"):
        check(note.get(field) is not None, f"loanNote.{field} is missing")
    check(note.get("chainStatus") == "minted", f"chainStatus {note.get('chainStatus')!r}")
    ctx["tokenId"], ctx["auditHash"] = note["tokenId"], note["auditHash"]
    return f"token {note['tokenId']} minted, tx {note['txHash'][:12]}…"


def audit_check(ctx) -> dict:
    return expect(ctx["client"].get(f"{API}/applications/{ctx['id']}/audit-check",
                                    headers=ctx["underwriter"]), 200, "GET audit-check")


def step_audit_hash_matches(ctx):
    a = audit_check(ctx)
    check(a["matches"] is True, "matches is false right after approval")
    check(a["recomputedHash"] == a["storedHash"] == a["onChainHash"] == ctx["auditHash"],
          "recomputed, stored and on-chain hashes differ")
    check(a["onChainStatus"] == "minted", f"onChainStatus {a['onChainStatus']!r}")
    return f"recomputed = stored = on-chain = {a['onChainHash'][:16]}…"


def set_ltv(ctx, value: float) -> None:
    body = {"fields": {"metrics": {"mapValue": {"fields": {"ltv": {"doubleValue": value}}}}}}
    expect(ctx["client"].patch(f"{FIRESTORE}/applications/{ctx['id']}",
                               params={"updateMask.fieldPaths": "metrics.ltv"},
                               json=body, headers=OWNER), 200, "Firestore patch")


def step_changed_record_is_caught(ctx):
    doc = expect(ctx["client"].get(f"{FIRESTORE}/applications/{ctx['id']}", headers=OWNER),
                 200, "Firestore application")
    original = doc["fields"]["metrics"]["mapValue"]["fields"]["ltv"]["doubleValue"]
    set_ltv(ctx, original / 2)
    try:
        check(audit_check(ctx)["matches"] is False, "a changed LTV was NOT detected")
    finally:
        set_ltv(ctx, original)
    check(audit_check(ctx)["matches"] is True, "matches is not true after restoring")
    return f"LTV {original} → {original / 2}: matches false; restored: matches true"


def step_no_second_mint(ctx):
    expect(ctx["client"].post(f"{API}/applications/{ctx['id']}/status",
                              json={"to": "underwriter_approved", "reason": "again"},
                              headers=ctx["underwriter"]), 409, "approve twice")
    return "409 invalid_transition, no second loan note"


STEPS = [
    ("Stack is up, demo users sign in", step_stack_is_up),
    ("Borrower gets a valuation", step_valuation),
    ("Borrower applies", step_borrower_applies),
    ("AI committee decides", step_ai_decides),
    ("Underwriter approves, loan note minted", step_underwriter_approves),
    ("Audit hash matches the chain", step_audit_hash_matches),
    ("Changed record is caught", step_changed_record_is_caught),
    ("Second approval is refused", step_no_second_mint),
]


@dataclass
class Result:
    name: str
    ok: bool
    seconds: float
    detail: str


def git_commit() -> str:
    out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                         capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT,
                           capture_output=True, text=True).stdout.strip()
    return f"{out}{' (uncommitted changes)' if dirty else ''}"


def write_report(results: list[Result], ctx: dict, started: datetime) -> Path:
    passed = len(results) == len(STEPS) and all(r.ok for r in results)
    lines = [
        f"# End-to-end run {started:%Y-%m-%d %H:%M} UTC (US-605)", "",
        f"- Result: **{'PASS' if passed else 'FAIL'}**",
        f"- Commit: `{git_commit()}`",
        f"- Committee: {ctx.get('committee', 'not reached')}",
        f"- Application: {ctx.get('id', 'not created')}", "",
        "| # | Step | Result | Time (s) | Details |", "|---|---|---|---|---|",
    ]
    for i, r in enumerate(results, 1):
        detail = r.detail.replace("|", "\\|").replace("\n", " ")
        lines.append(f"| {i} | {r.name} | {'Pass' if r.ok else '**Fail**'} | {r.seconds} | {detail} |")
    for name, _ in STEPS[len(results):]:
        lines.append(f"| - | {name} | Not run | | |")
    path = ROOT / "docs" / "e2e" / f"{started:%Y-%m-%d-%H%M}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--agents", action="store_true",
                        help="fail if the stub committee ran instead of the AI agents")
    parser.add_argument("--timeout", type=float,
                        help="seconds to wait for the committee (default 30, 300 with --agents)")
    args = parser.parse_args()

    started = datetime.now(UTC)
    ctx = {"agents": args.agents, "timeout": args.timeout or (300 if args.agents else 30)}
    results: list[Result] = []
    with httpx.Client(timeout=60) as client:
        ctx["client"] = client
        for name, step in STEPS:
            t0 = time.perf_counter()
            try:
                detail, ok = step(ctx), True
            except (StepFailed, httpx.HTTPError, KeyError) as e:
                detail, ok = f"{type(e).__name__}: {e}", False
            results.append(Result(name, ok, round(time.perf_counter() - t0, 2), detail))
            print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")
            if not ok:
                break
    print(f"\nReport: {write_report(results, ctx, started).relative_to(ROOT)}")
    return 0 if len(results) == len(STEPS) and all(r.ok for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
