"""Fill the LOCAL Firebase emulators with fictional demo data.

Creates: 7 borrowers, 2 brokers, 1 underwriter (with role custom claims), the 7
applications shown on mock-up screen W-02 (one in every lifecycle state), and the
M-05 message thread. All names, emails and figures are fictional.

US-604: the data is consistent, because it goes through the backend's own code:
- metrics from the calculation module (integrations.compute_metrics), greenIncentive (US-501);
- every application past "applied" has a stub committee deliberation + aiRecommendation,
  written by FirestoreRepository.record_deliberation (isStub: true, same shape as the API);
- decided applications have application.decision and decisions/{id}.
With --chain (anvil running, LoanNote deployed, AL_BORROWER_REF_SALT set) the approved,
funded and closed applications are approved through decisions.apply_decision (real mint +
audit hash) and moved through the US-323 path, so GET /applications/{id}/audit-check returns
matches: true. Without --chain they keep loanNote: null and a warning is printed. No made-up
hashes are ever written.

Usage (emulators must be running, see README):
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
         ber="B2", asking=395000, loan=335000, income=95000, debts=300, deposit=60000,
         risk="low", days_ago=0,
         valuation=dict(estimate=380000, low=360000, high=400000, modelVersion="seed")),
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
         ber="B3", asking=325000, loan=260000, income=88000, debts=200, deposit=65000,
         risk="low", days_ago=24),
]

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


def _application_data(a: dict, names: dict) -> dict:
    data = {
        "borrowerId": a["borrower"], "borrowerName": names[a["borrower"]],
        "brokerId": a["broker"], "buyerType": "first_time",
        "financials": {"grossAnnualIncome": a["income"], "monthlyDebts": a["debts"],
                       "deposit": a["deposit"], "loanAmount": a["loan"], "termYears": 30},
        "property": {"county": a["county"], "floorAreaM2": a["area"], "bedrooms": a["beds"],
                     "propertyType": a["ptype"], "ber": a["ber"], "askingPrice": a["asking"]},
        "valuation": a.get("valuation"),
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
    args = parser.parse_args()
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
    names = {}

    for uid, name, role in USERS:
        email = f"{uid.split('-', 1)[1]}@example.com"
        auth.create_user(uid=uid, email=email, password=PASSWORD, display_name=name)
        if role != "borrower":
            auth.set_custom_user_claims(uid, {"role": role})
        db.document(f"users/{uid}").set({"uid": uid, "email": email, "displayName": name,
                                         "role": role, "createdAt": now})
        names[uid] = name

    for a in APPLICATIONS:
        start = now - timedelta(days=a["days_ago"], hours=12)
        doc = new_application_doc(a["ref"], _application_data(a, names), a["borrower"], start)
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
