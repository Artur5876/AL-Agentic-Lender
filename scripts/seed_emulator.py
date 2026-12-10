"""Fill the LOCAL Firebase emulators with fictional demo data.

Creates: 7 borrowers, 2 brokers, 1 underwriter (with role custom claims), the 7
applications shown on mock-up screen W-02 (one in every lifecycle state), and the
M-05 message thread. All names, emails and figures are fictional.

US-604: the data is consistent, because it goes through the backend's own code:
- every application's valuation comes from the valuation model, exactly as the API does it
  (integrations.estimate_value, saved like POST /valuations, linked like POST /applications).
  There are no valuation numbers in this file, and it refuses to seed with the stub model;
- metrics from the calculation module (integrations.compute_metrics), greenIncentive (US-501);
- every application past "applied" has a stub committee deliberation + aiRecommendation,
  written by FirestoreRepository.record_deliberation (isStub: true, same shape as the API);
- decided applications have application.decision and decisions/{id}.
With --chain (anvil running, LoanNote deployed, AL_BORROWER_REF_SALT set) the approved,
funded and closed applications are approved through decisions.apply_decision (real mint +
audit hash) and moved through the US-323 path, so GET /applications/{id}/audit-check returns
matches: true. Without --chain they keep loanNote: null and a warning is printed. No made-up
hashes are ever written.

Story check (D9): before anything is wiped, the model valuations and calc-module metrics are
checked against each application's W-02 story. It stops with a table (exit code 1) if an
underwriter_approved / funded / closed application fails a calc check, if the declined one
passes them all or its reason does not name a failing check, or if Aoife's live-demo
application (AL-2026-0117) fails a check. Re-run it whenever the valuation model changes.

Usage (emulators must be running, see README):
    python scripts/seed_emulator.py --check-only   # story check only; no emulators needed
    export FIRESTORE_EMULATOR_HOST=localhost:8080
    export FIREBASE_AUTH_EMULATOR_HOST=localhost:9099
    python scripts/seed_emulator.py            # Firestore + Auth only
    python scripts/seed_emulator.py --chain    # also real loan notes on the local chain

It REFUSES to run unless both emulator variables are set and the project ID starts
with "demo-", so it can never write to a real Firebase project. It wipes the
emulators first, so running it twice gives the same result.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "ai"))  # calculation module, as in backend/pyproject.toml

from app import integrations  # noqa: E402
from app.auth import CurrentUser  # noqa: E402
from app.chain import ChainError, make_chain  # noqa: E402
from app.config import Settings  # noqa: E402
from app.decisions import MintFailed, apply_decision  # noqa: E402
from app.green import green_incentive  # noqa: E402
from app.lifecycle import Actor, Status  # noqa: E402
from app.loan_status import apply_loan_status  # noqa: E402
from app.repository import FirestoreRepository, new_application_doc  # noqa: E402

PROJECT_ID = os.environ.get("AL_FIREBASE_PROJECT_ID", "demo-al-group11")
PASSWORD = "al-demo-pass"  # emulator-only demo password, not a real secret

USERS = [
    # uid, display name, role
    ("uw-rachel", "Rachel O'Connor", "underwriter"),
    ("broker-ciaran", "Ciarán Walsh", "broker"),
    ("broker-orla", "Orla Hayes", "broker"),
    ("borrower-aoife", "Aoife Byrne", "borrower"),
    ("borrower-sean", "Seán Doyle", "borrower"),
    ("borrower-niamh", "Niamh Kelly", "borrower"),
    ("borrower-darragh", "Darragh Quinn", "borrower"),
    ("borrower-emma", "Emma Nolan", "borrower"),
    ("borrower-patrick", "Patrick Ward", "borrower"),
    ("borrower-lucy", "Lucy Brennan", "borrower"),
]

# Mock-up W-02 inputs. Metrics are computed by the calculation module (US-410), not typed in.
APPLICATIONS = [
    dict(ref="AL-2026-0121", borrower="borrower-sean", broker="broker-ciaran",
         status=Status.APPLIED, county="Dublin", ptype="apartment", beds=2, area=68,
         ber="C1", asking=345000, loan=310000, income=82000, debts=250, deposit=35000,
         risk="medium", days_ago=0),
    dict(ref="AL-2026-0117", borrower="borrower-aoife", broker="broker-ciaran",
         status=Status.AI_DELIBERATED, county="Cork", ptype="semi_detached", beds=3, area=110,
         ber="B2", asking=395000, loan=300000, income=95000, debts=300, deposit=95000,
         risk="low", days_ago=0),
    dict(ref="AL-2026-0115", borrower="borrower-niamh", broker="broker-ciaran",
         status=Status.UNDERWRITER_APPROVED, county="Galway", ptype="terraced", beds=3,
         area=95, ber="C2", asking=320000, loan=240000, income=78000, debts=0,
         deposit=80000, risk="low", days_ago=1),
    dict(ref="AL-2026-0112", borrower="borrower-darragh", broker="broker-orla",
         status=Status.CONDITIONALLY_APPROVED, county="Kildare", ptype="detached", beds=4,
         area=180, ber="B3", asking=563000, loan=520000, income=140000, debts=650,
         deposit=43000, risk="high", days_ago=1),
    dict(ref="AL-2026-0108", borrower="borrower-emma", broker="broker-ciaran",
         status=Status.FUNDED, county="Limerick", ptype="bungalow", beds=3, area=120,
         ber="C3", asking=300000, loan=210000, income=70000, debts=0, deposit=90000,
         risk="low", days_ago=2),
    dict(ref="AL-2026-0104", borrower="borrower-patrick", broker="broker-orla",
         status=Status.DECLINED, county="Cork", ptype="apartment", beds=2, area=72,
         ber="D1", asking=313500, loan=295000, income=68000, debts=900, deposit=18500,
         risk="high", days_ago=2),
    dict(ref="AL-2026-0099", borrower="borrower-lucy", broker="broker-orla",
         status=Status.CLOSED, county="Waterford", ptype="semi_detached", beds=3, area=105,
         ber="B3", asking=325000, loan=240000, income=88000, debts=200, deposit=85000,
         risk="low", days_ago=24),
]

LIVE_DEMO_REF = "AL-2026-0117"  # Aoife: the application approved live in the demo
MUST_PASS = {Status.UNDERWRITER_APPROVED, Status.FUNDED, Status.CLOSED}
# Calc-module check -> the word a decline reason must use to name it.
CHECK_WORDS = {"ltiOk": "LTI", "ltvOk": "LTV", "dtiOk": "DTI", "stressedDtiOk": "DTI"}

UNDERWRITER = CurrentUser(uid="uw-rachel", role=Actor.UNDERWRITER, name="Rachel O'Connor")
REASONS = {Status.CONDITIONALLY_APPROVED: "Approve subject to two more payslips.",
           Status.DECLINED: "LTV above the 90% limit."}
# Underwriter decision each target needs; funded/closed go through approval first.
DECISION_FOR = {Status.UNDERWRITER_APPROVED: Status.UNDERWRITER_APPROVED,
                Status.CONDITIONALLY_APPROVED: Status.CONDITIONALLY_APPROVED,
                Status.DECLINED: Status.DECLINED,
                Status.FUNDED: Status.UNDERWRITER_APPROVED,
                Status.CLOSED: Status.UNDERWRITER_APPROVED}
AFTER_APPROVAL = {Status.FUNDED: [Status.FUNDED],
                  Status.CLOSED: [Status.FUNDED, Status.CLOSED]}
STEP = timedelta(hours=3)


def _guard() -> tuple[str, str]:
    fs_host = os.environ.get("FIRESTORE_EMULATOR_HOST")
    auth_host = os.environ.get("FIREBASE_AUTH_EMULATOR_HOST")
    if not fs_host or not auth_host or not PROJECT_ID.startswith("demo-"):
        sys.exit("Refusing to run: set FIRESTORE_EMULATOR_HOST and FIREBASE_AUTH_EMULATOR_HOST, "
                 "and use a demo-* project ID. This script only writes to local emulators.")
    return fs_host, auth_host


def _wipe(fs_host: str, auth_host: str) -> None:
    for url in (
        f"http://{fs_host}/emulator/v1/projects/{PROJECT_ID}/databases/(default)/documents",
        f"http://{auth_host}/emulator/v1/projects/{PROJECT_ID}/accounts",
    ):
        urllib.request.urlopen(urllib.request.Request(url, method="DELETE"), timeout=10)


def _property_spec(a: dict) -> dict:
    """The POST /valuations body (PropertySpec) for one seed application."""
    return {"county": a["county"], "floorAreaM2": a["area"], "bedrooms": a["beds"],
            "propertyType": a["ptype"], "ber": a["ber"]}


def model_valuations() -> dict[str, dict]:
    """estimate_value for every seed application, as POST /valuations computes it.
    Exits if the model is missing (stub fallback): seed values must come from the model."""
    vals = {a["ref"]: integrations.estimate_value(_property_spec(a)) for a in APPLICATIONS}
    if any(v["modelVersion"] == integrations.STUB_MODEL_VERSION for v in vals.values()):
        sys.exit(f"Refusing to seed: the valuation model is missing, so estimate_value "
                 f"returned the stub ({integrations.STUB_MODEL_VERSION}). Put the trained "
                 f"model in ai/valuation/model.joblib (see ai/valuation/train.py).")
    return vals


def story_problems(a: dict, metrics: dict) -> list[str]:
    """Why this application's numbers do not fit its W-02 story ([] if they do)."""
    failed = [k for k, ok in metrics["checks"].items() if not ok]
    problems = []
    if a["status"] in MUST_PASS and failed:
        problems.append(f"{a['status'].value} but fails a calc check")
    if a["ref"] == LIVE_DEMO_REF and failed:
        problems.append("live-demo application fails a calc check")
    if a["status"] == Status.DECLINED:
        reason = REASONS[Status.DECLINED]
        if not failed:
            problems.append("declined but passes every calc check")
        elif not any(CHECK_WORDS[k] in reason for k in failed):
            problems.append(f"decline reason {reason!r} names none of the failed checks")
    return problems


def story_check(valuations: dict[str, dict], names: dict) -> bool:
    """Print the D9 table; return True if every application fits its story."""
    rows, ok = [], True
    for a in APPLICATIONS:
        m = _application_data(a, names, _link(valuations[a["ref"]], None))["metrics"]
        failed = [k for k, passed in m["checks"].items() if not passed]
        problems = story_problems(a, m)
        ok = ok and not problems
        lti = "-" if m["lti"] is None else f"{m['lti']:.2f}"
        rows.append((a["ref"], a["status"].value, f"{valuations[a['ref']]['estimate']:,.0f}",
                     f"{a['asking']:,}", f"{a['loan']:,}", f"{m['ltv']:.1%}", lti,
                     ", ".join(failed) or "-", "; ".join(problems) or "ok"))
    head = ("ref", "status", "estimate", "asking", "loan", "LTV", "LTI", "failed checks",
            "story")
    widths = [max(len(r[i]) for r in [head, *rows]) for i in range(len(head))]
    model = sorted({v["modelVersion"] for v in valuations.values()})
    print(f"Story check (valuation model {', '.join(model)}):")
    for r in [head, *rows]:
        print("  " + "  ".join(c.ljust(w) for c, w in zip(r, widths, strict=True)))
    return ok


def _link(valuation: dict, valuation_id: str | None) -> dict:
    """applications/{id}.valuation, as POST /applications links a saved valuation."""
    linked = {k: valuation[k] for k in ("estimate", "low", "high", "modelVersion")}
    linked["valuationId"] = valuation_id
    return linked


def _application_data(a: dict, names: dict, valuation: dict) -> dict:
    data = {
        "borrowerId": a["borrower"], "borrowerName": names[a["borrower"]],
        "brokerId": a["broker"], "buyerType": "first_time",
        "financials": {"grossAnnualIncome": a["income"], "monthlyDebts": a["debts"],
                       "deposit": a["deposit"], "loanAmount": a["loan"], "termYears": 30},
        "property": {"county": a["county"], "floorAreaM2": a["area"], "bedrooms": a["beds"],
                     "propertyType": a["ptype"], "ber": a["ber"], "askingPrice": a["asking"]},
        "valuation": valuation,
    }
    data["metrics"] = integrations.compute_metrics(data)  # same call as POST /applications
    data["greenIncentive"] = green_incentive(a["ber"], Settings().default_apr_bps)
    return data


def _deliberate(repo: FirestoreRepository, app_id: str, at: datetime) -> None:
    """Stub committee result stored exactly as deliberation.deliberate() stores it."""
    result = integrations.validate_committee_result(
        integrations.stub_committee(repo.get_application(app_id)))
    deliberation = {"applicationId": app_id, "status": "completed", "startedAt": at,
                    "completedAt": at, "finalDecision": result["decision"],
                    "creditMemo": result["creditMemo"], "isStub": result["isStub"]}
    recommendation = {"decision": result["decision"], "deliberationId": app_id,
                      "completedAt": at}
    repo.record_deliberation(app_id, deliberation, result["steps"], recommendation, at)


def _approve_without_chain(repo: FirestoreRepository, app: dict, at: datetime) -> None:
    """Approval with NO loan note (no --chain): decision stored, loanNote stays null."""
    decision = {"outcome": Status.UNDERWRITER_APPROVED.value, "reason": None,
                "by": UNDERWRITER.uid, "at": at}
    repo.record_decision(app["id"], Status.UNDERWRITER_APPROVED, Actor.UNDERWRITER,
                         UNDERWRITER.uid, None, at, decision,
                         {"applicationId": app["id"], "brokerId": app.get("brokerId"),
                          **decision, "auditHash": None, "auditTxHash": None}, None)


def _advance(repo, chain, settings, a: dict, start: datetime) -> None:
    """Move one application from applied to its W-02 status through the backend code."""
    app_id, target, at = a["ref"], a["status"], start
    if target == Status.APPLIED:
        return
    at += STEP
    _deliberate(repo, app_id, at)
    decision = DECISION_FOR.get(target)
    if decision is None:
        return
    at += STEP
    app = repo.get_application(app_id)
    if decision == Status.UNDERWRITER_APPROVED and chain is None:
        _approve_without_chain(repo, app, at)
    else:  # real mint + audit hash with --chain; conditional/declined never touch the chain
        apply_decision(app, decision, UNDERWRITER, REASONS.get(decision), at, repo,
                       chain, settings)
    for nxt in AFTER_APPROVAL.get(target, []):
        at += STEP
        app = repo.get_application(app_id)
        if chain is None:
            repo.change_status(app_id, nxt, Actor.UNDERWRITER, UNDERWRITER.uid, None, at)
        else:
            apply_loan_status(app, nxt, UNDERWRITER, None, at, repo, chain)


def _chain(settings: Settings):
    """Real LoanNote chain for --chain, checked before anything is written."""
    if not settings.borrower_ref_salt or not settings.borrower_ref_salt.get_secret_value():
        sys.exit("--chain needs AL_BORROWER_REF_SALT (copy .env.example to .env and set it).")
    chain = make_chain(settings)
    try:
        chain._connect()  # fail now with a clear message, not halfway through the seed
    except ChainError as exc:
        sys.exit(f"--chain: {exc}\nStart anvil and run `npm run deploy:local` in contracts/.")
    return chain


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--chain", action="store_true",
                        help="mint real loan notes on the local chain (anvil + deployed LoanNote)")
    parser.add_argument("--check-only", action="store_true",
                        help="run the story check and exit; writes nothing")
    args = parser.parse_args()
    names = {uid: name for uid, name, _ in USERS}
    valuations = model_valuations()
    story_ok = story_check(valuations, names)
    if not story_ok:
        sys.exit("Story check FAILED: the model's valuations no longer fit the W-02 stories. "
                 "Nothing was written. Change the synthetic loan/deposit values (keep "
                 "loan + deposit = asking price; never edit a valuation) and run again.")
    if args.check_only:
        return
    fs_host, auth_host = _guard()
    import firebase_admin
    from firebase_admin import auth
    from google.auth.credentials import AnonymousCredentials
    from google.cloud import firestore

    settings, chain = None, None
    if args.chain:
        dep = os.environ.get("AL_CHAIN_DEPLOYMENT_FILE",
                             str(ROOT / "contracts" / "deployments" / "local.json"))
        settings = Settings(chain_mode="web3", chain_deployment_file=dep)
        chain = _chain(settings)

    _wipe(fs_host, auth_host)
    firebase_admin.initialize_app(options={"projectId": PROJECT_ID})
    db = firestore.Client(project=PROJECT_ID, credentials=AnonymousCredentials())
    repo = FirestoreRepository(PROJECT_ID, client=db)
    now = datetime.now(UTC).replace(microsecond=0)

    for uid, name, role in USERS:
        email = f"{uid.split('-', 1)[1]}@example.com"
        auth.create_user(uid=uid, email=email, password=PASSWORD, display_name=name)
        if role != "borrower":
            auth.set_custom_user_claims(uid, {"role": role})
        db.document(f"users/{uid}").set({"uid": uid, "email": email, "displayName": name,
                                         "role": role, "createdAt": now})

    for a in APPLICATIONS:
        start = now - timedelta(days=a["days_ago"], hours=12)
        # Saved like POST /valuations (by the borrower), then linked like POST /applications.
        v = valuations[a["ref"]]
        saved = repo.save_valuation({"inputs": _property_spec(a), **v,
                                     "requestedBy": a["borrower"]}, start)
        data = _application_data(a, names, _link(v, saved["id"]))
        doc = new_application_doc(a["ref"], data, a["borrower"], start)
        doc["riskTier"] = a["risk"]
        db.document(f"applications/{a['ref']}").set(doc)
        try:
            _advance(repo, chain, settings, a, start)
        except MintFailed as exc:
            sys.exit(f"{a['ref']}: {exc}")

    db.document("counters/applications-2026").set({"next": 122})

    thread = db.collection("applications/AL-2026-0117/messages")
    messages = [
        ("broker-ciaran", "broker",
         "Hi Aoife, I'm handling your application. Let me know if you have questions."),
        ("borrower-aoife", "borrower",
         "Thanks! How long does the underwriter review usually take?"),
        ("broker-ciaran", "broker",
         "Usually 1-2 working days. You'll see the status change in the app."),
    ]
    for i, (sender, role, text) in enumerate(messages):
        thread.add({"senderId": sender, "senderRole": role, "text": text,
                    "sentAt": now - timedelta(minutes=30 - 10 * i)})

    notes = {}
    for a in APPLICATIONS:
        stored = repo.get_application(a["ref"])
        note = stored.get("loanNote")
        notes[a["ref"]] = {"status": stored["status"],
                           "valuation": {k: stored["valuation"][k]
                                         for k in ("estimate", "modelVersion")},
                           "loanNote": None if note is None else
                           {k: note.get(k) for k in ("tokenId", "chainStatus", "aprBps")}}
    print(json.dumps({
        "project": PROJECT_ID,
        "chain": bool(chain),
        "password_for_all_demo_users": PASSWORD,
        "logins": {f"{u.split('-', 1)[1]}@example.com": r for u, _, r in USERS},
        "applications": notes,
    }, indent=2))
    if chain is None:
        print("WARNING: seeded without --chain, so the approved/funded/closed applications "
              "have loanNote: null (no loan note, no audit hash; audit-check returns 409). "
              "Run with --chain (anvil + `npm run deploy:local`) for real loan notes.",
              file=sys.stderr)


if __name__ == "__main__":
    main()
