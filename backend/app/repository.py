"""Data access for applications and valuations.

Two implementations with the same methods:
- InMemoryRepository: a dict guarded by a lock. Used by the unit tests.
- FirestoreRepository: Cloud Firestore (or the emulator). Uses transactions so that
  "read current status -> check -> write new status" cannot be interleaved by a
  second request (two underwriters clicking at the same moment).

KI-12 (D8): an approval mints on-chain BEFORE its transaction, so it first takes a claim
(claim_for_mint sets applications/{id}.mintClaim = {by, at}, one transaction / one lock).
A second decision while the claim is younger than 5 minutes gets DecisionInProgress (409).
record_decision clears the claim in its transaction; release_mint_claim clears it after a
failed mint.

Documents are stored in the Firestore format from docs/data-model.md (camelCase keys).
"""

from __future__ import annotations

import copy
import os
import threading
import uuid
from datetime import datetime
from typing import Protocol

from .lifecycle import (
    INITIAL_STATUS,
    Actor,
    Status,
    check_mint_claim,
    check_transition,
    history_entry,
)


class NotFound(Exception):
    pass


def step_id(index: int, step: dict) -> str:
    """Document ID for deliberations/{appId}/steps/{stepId}: keeps the agents in order."""
    return f"{index + 1:02d}-{step['agent']}"


def make_reference(year: int, number: int) -> str:
    return f"AL-{year}-{number:04d}"


def new_application_doc(
    reference: str, data: dict, actor_uid: str, now: datetime
) -> dict:
    """Build the stored document for a new application (status = applied)."""
    first = history_entry(INITIAL_STATUS, now, actor_uid, Actor.BORROWER)
    return {
        **data,
        "reference": reference,
        "status": INITIAL_STATUS.value,
        "statusHistory": [first.to_dict()],
        "metrics": data.get("metrics"),
        "riskTier": None,
        "aiRecommendation": None,
        "decision": None,
        "loanNote": None,
        "payment": None,
        "createdAt": now,
        "updatedAt": now,
    }


class Repository(Protocol):
    def create_application(self, data: dict, actor_uid: str, now: datetime) -> dict: ...
    def get_application(self, app_id: str) -> dict | None: ...
    def list_applications(self) -> list[dict]: ...
    def change_status(
        self, app_id: str, target: Status, actor: Actor, actor_uid: str,
        reason: str | None, now: datetime,
    ) -> dict: ...
    def save_valuation(self, data: dict, now: datetime) -> dict: ...
    def get_valuation(self, valuation_id: str) -> dict | None: ...
    def record_deliberation(
        self, app_id: str, deliberation: dict, steps: list[dict],
        recommendation: dict, now: datetime,
    ) -> dict: ...
    def get_deliberation(self, app_id: str) -> dict | None: ...
    def record_decision(
        self, app_id: str, target: Status, actor: Actor, actor_uid: str, reason: str | None,
        now: datetime, decision: dict, decision_doc: dict, loan_note: dict | None,
    ) -> dict: ...
    def list_decisions(self, app_id: str) -> list[dict]: ...
    def claim_for_mint(self, app_id: str, uid: str, now: datetime) -> None: ...
    def release_mint_claim(self, app_id: str, uid: str) -> None: ...
    def get_user(self, uid: str) -> dict | None: ...
    def assign_broker(self, app_id: str, broker_id: str, now: datetime) -> dict: ...
    def record_chain_status(
        self, app_id: str, target: Status, actor: Actor, actor_uid: str, reason: str | None,
        now: datetime, chain_status: str, tx_hash: str,
    ) -> dict: ...
    def record_payment(self, app_id: str, payment_id: str, doc: dict, now: datetime) -> dict: ...
    def get_payment(self, payment_id: str) -> dict | None: ...


class InMemoryRepository:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._apps: dict[str, dict] = {}
        self._valuations: dict[str, dict] = {}
        self._deliberations: dict[str, dict] = {}
        self._decisions: dict[str, dict] = {}
        self._users: dict[str, dict] = {}
        self._payments: dict[str, dict] = {}
        self._counters: dict[int, int] = {}

    def create_application(self, data: dict, actor_uid: str, now: datetime) -> dict:
        with self._lock:
            n = self._counters.get(now.year, 1)
            self._counters[now.year] = n + 1
            ref = make_reference(now.year, n)
            doc = new_application_doc(ref, data, actor_uid, now)
            self._apps[ref] = doc
            return {"id": ref, **doc}

    def get_application(self, app_id: str) -> dict | None:
        with self._lock:
            doc = self._apps.get(app_id)
            return {"id": app_id, **doc} if doc else None

    def list_applications(self) -> list[dict]:
        """Every application, read-only copies (US-241 stress test)."""
        with self._lock:
            return [copy.deepcopy({"id": k, **v}) for k, v in self._apps.items()]

    def change_status(self, app_id, target, actor, actor_uid, reason, now) -> dict:
        with self._lock:  # check + write happen as one step
            doc = self._apps.get(app_id)
            if doc is None:
                raise NotFound(app_id)
            check_transition(Status(doc["status"]), target, actor, reason)
            entry = history_entry(target, now, actor_uid, actor, reason).to_dict()
            doc["status"] = target.value
            doc["statusHistory"] = [*doc["statusHistory"], entry]
            doc["updatedAt"] = now
            return {"id": app_id, **doc}

    def save_valuation(self, data: dict, now: datetime) -> dict:
        vid = uuid.uuid4().hex
        doc = {**data, "createdAt": now}
        with self._lock:
            self._valuations[vid] = doc
        return {"id": vid, **doc}

    def get_valuation(self, valuation_id: str) -> dict | None:
        with self._lock:
            doc = self._valuations.get(valuation_id)
            return {"id": valuation_id, **doc} if doc else None

    def record_deliberation(self, app_id, deliberation, steps, recommendation, now) -> dict:
        """Save the committee result AND move applied -> ai_deliberated as one step.
        If the state machine refuses, nothing is written."""
        with self._lock:
            doc = self._apps.get(app_id)
            if doc is None:
                raise NotFound(app_id)
            check_transition(Status(doc["status"]), Status.AI_DELIBERATED, Actor.SYSTEM)
            entry = history_entry(Status.AI_DELIBERATED, now, "system", Actor.SYSTEM).to_dict()
            self._deliberations[app_id] = {
                "doc": dict(deliberation),
                "steps": {step_id(i, st): dict(st) for i, st in enumerate(steps)},
            }
            doc["status"] = Status.AI_DELIBERATED.value
            doc["statusHistory"] = [*doc["statusHistory"], entry]
            doc["aiRecommendation"] = dict(recommendation)
            doc["updatedAt"] = now
            return {"id": app_id, **doc}

    def get_deliberation(self, app_id: str) -> dict | None:
        with self._lock:
            d = self._deliberations.get(app_id)
            if d is None:
                return None
            steps = [{"id": k, **v} for k, v in sorted(d["steps"].items())]
            return {"id": app_id, **d["doc"], "steps": steps}

    def record_decision(self, app_id, target, actor, actor_uid, reason, now,
                        decision, decision_doc, loan_note) -> dict:
        """Status change + application.decision (+ loanNote) + decisions/{id}, as one step."""
        with self._lock:
            doc = self._apps.get(app_id)
            if doc is None:
                raise NotFound(app_id)
            check_transition(Status(doc["status"]), target, actor, reason)
            if target != Status.UNDERWRITER_APPROVED:
                check_mint_claim(doc, now)  # KI-12: an approval is minting right now
            entry = history_entry(target, now, actor_uid, actor, reason).to_dict()
            self._decisions[uuid.uuid4().hex] = dict(decision_doc)
            doc["status"] = target.value
            doc["statusHistory"] = [*doc["statusHistory"], entry]
            doc["decision"] = dict(decision)
            if loan_note is not None:
                doc["loanNote"] = dict(loan_note)
            if doc.get("mintClaim") is not None:
                doc["mintClaim"] = None
            doc["updatedAt"] = now
            return {"id": app_id, **doc}

    def list_decisions(self, app_id: str) -> list[dict]:
        with self._lock:
            return [{"id": k, **v} for k, v in self._decisions.items()
                    if v.get("applicationId") == app_id]

    def claim_for_mint(self, app_id, uid, now) -> None:
        """KI-12: re-check that approval is allowed and that no other claim is active, then
        set mintClaim, all under the lock."""
        with self._lock:
            doc = self._apps.get(app_id)
            if doc is None:
                raise NotFound(app_id)
            check_transition(Status(doc["status"]), Status.UNDERWRITER_APPROVED,
                             Actor.UNDERWRITER)
            check_mint_claim(doc, now)
            doc["mintClaim"] = {"by": uid, "at": now}

    def release_mint_claim(self, app_id, uid) -> None:
        """After a failed mint: clear the claim if it is still this user's."""
        with self._lock:
            doc = self._apps.get(app_id)
            if doc and (doc.get("mintClaim") or {}).get("by") == uid:
                doc["mintClaim"] = None

    def add_user(self, uid: str, data: dict) -> None:
        """Tests only: what the seed script / registration writes to users/{uid}."""
        with self._lock:
            self._users[uid] = {"uid": uid, **data}

    def get_user(self, uid: str) -> dict | None:
        with self._lock:
            doc = self._users.get(uid)
            return dict(doc) if doc else None

    def assign_broker(self, app_id, broker_id, now) -> dict:
        """US-304: set applications/{id}.brokerId and the brokerId copy on its decisions
        (the decisions rule reads that copy), as one step. Status is not changed."""
        with self._lock:
            doc = self._apps.get(app_id)
            if doc is None:
                raise NotFound(app_id)
            for d in self._decisions.values():
                if d.get("applicationId") == app_id:
                    d["brokerId"] = broker_id
            doc["brokerId"] = broker_id
            doc["updatedAt"] = now
            return {"id": app_id, **doc}

    def record_payment(self, app_id, payment_id, doc, now) -> dict:
        """US-151: payments/{paymentId} + application.payment, as one step. Same payment
        again: returns the stored record, writes nothing. Other payment already: AlreadyPaid."""
        from .payments import AlreadyPaid
        with self._lock:
            app = self._apps.get(app_id)
            if app is None:
                raise NotFound(app_id)
            paid = (app.get("payment") or {}).get("status") == "paid"
            if paid and app["payment"].get("paymentId") == payment_id:
                return {"id": payment_id, **self._payments[payment_id]}
            if paid:
                raise AlreadyPaid(f"Application {app_id} is already paid.")
            self._payments[payment_id] = dict(doc)
            app["payment"] = {"status": "paid", "paymentId": payment_id}
            app["updatedAt"] = now
            return {"id": payment_id, **doc}

    def get_payment(self, payment_id: str) -> dict | None:
        with self._lock:
            doc = self._payments.get(payment_id)
            return {"id": payment_id, **doc} if doc else None

    def record_chain_status(self, app_id, target, actor, actor_uid, reason, now,
                            chain_status, tx_hash) -> dict:
        """US-323: status change + loanNote.chainStatus/chainStatusTxHash, as one step."""
        with self._lock:
            doc = self._apps.get(app_id)
            if doc is None:
                raise NotFound(app_id)
            check_transition(Status(doc["status"]), target, actor, reason)
            entry = history_entry(target, now, actor_uid, actor, reason).to_dict()
            doc["status"] = target.value
            doc["statusHistory"] = [*doc["statusHistory"], entry]
            doc["loanNote"] = {**doc["loanNote"], "chainStatus": chain_status,
                               "chainStatusTxHash": tx_hash}
            doc["updatedAt"] = now
            return {"id": app_id, **doc}


def firestore_client(project_id: str):
    """Return a Firestore client. With FIRESTORE_EMULATOR_HOST set it talks to the
    local emulator and needs no credentials; otherwise it uses the service account
    from GOOGLE_APPLICATION_CREDENTIALS (never commit that file)."""
    from google.cloud import firestore

    if os.environ.get("FIRESTORE_EMULATOR_HOST"):
        from google.auth.credentials import AnonymousCredentials

        return firestore.Client(project=project_id, credentials=AnonymousCredentials())
    return firestore.Client(project=project_id)


class FirestoreRepository:
    def __init__(self, project_id: str, client=None) -> None:
        from google.cloud import firestore

        self._fs = firestore
        self._db = client or firestore_client(project_id)

    def create_application(self, data: dict, actor_uid: str, now: datetime) -> dict:
        db, fs = self._db, self._fs
        counter_ref = db.collection("counters").document(f"applications-{now.year}")

        @fs.transactional
        def _create(tx) -> dict:
            snap = counter_ref.get(transaction=tx)
            n = snap.get("next") if snap.exists else 1
            ref = make_reference(now.year, n)
            doc = new_application_doc(ref, data, actor_uid, now)
            tx.set(counter_ref, {"next": n + 1})
            tx.create(db.collection("applications").document(ref), doc)
            return {"id": ref, **doc}

        return _create(db.transaction())

    def get_application(self, app_id: str) -> dict | None:
        snap = self._db.collection("applications").document(app_id).get()
        return {"id": snap.id, **snap.to_dict()} if snap.exists else None

    def list_applications(self) -> list[dict]:
        """Every application (US-241 stress test). Reads only."""
        return [{"id": snap.id, **snap.to_dict()}
                for snap in self._db.collection("applications").stream()]

    def change_status(self, app_id, target, actor, actor_uid, reason, now) -> dict:
        db, fs = self._db, self._fs
        ref = db.collection("applications").document(app_id)

        @fs.transactional
        def _change(tx) -> dict:
            snap = ref.get(transaction=tx)
            if not snap.exists:
                raise NotFound(app_id)
            doc = snap.to_dict()
            check_transition(Status(doc["status"]), target, actor, reason)
            entry = history_entry(target, now, actor_uid, actor, reason).to_dict()
            history = [*doc.get("statusHistory", []), entry]
            tx.update(ref, {"status": target.value, "statusHistory": history, "updatedAt": now})
            return {"id": app_id, **doc, "status": target.value,
                    "statusHistory": history, "updatedAt": now}

        return _change(db.transaction())

    def save_valuation(self, data: dict, now: datetime) -> dict:
        ref = self._db.collection("valuations").document()
        doc = {**data, "createdAt": now}
        ref.set(doc)
        return {"id": ref.id, **doc}

    def get_valuation(self, valuation_id: str) -> dict | None:
        snap = self._db.collection("valuations").document(valuation_id).get()
        return {"id": snap.id, **snap.to_dict()} if snap.exists else None

    def record_deliberation(self, app_id, deliberation, steps, recommendation, now) -> dict:
        """One transaction: check the state machine, write deliberations/{id} and its
        steps, then update the application. Either all of it is stored or none of it."""
        db, fs = self._db, self._fs
        app_ref = db.collection("applications").document(app_id)
        delib_ref = db.collection("deliberations").document(app_id)

        @fs.transactional
        def _record(tx) -> dict:
            snap = app_ref.get(transaction=tx)  # all reads before any write
            if not snap.exists:
                raise NotFound(app_id)
            doc = snap.to_dict()
            check_transition(Status(doc["status"]), Status.AI_DELIBERATED, Actor.SYSTEM)
            entry = history_entry(Status.AI_DELIBERATED, now, "system", Actor.SYSTEM).to_dict()
            history = [*doc.get("statusHistory", []), entry]
            tx.set(delib_ref, deliberation)
            for i, st in enumerate(steps):
                tx.set(delib_ref.collection("steps").document(step_id(i, st)), st)
            changes = {"status": Status.AI_DELIBERATED.value, "statusHistory": history,
                       "aiRecommendation": recommendation, "updatedAt": now}
            tx.update(app_ref, changes)
            return {"id": app_id, **doc, **changes}

        return _record(db.transaction())

    def get_deliberation(self, app_id: str) -> dict | None:
        ref = self._db.collection("deliberations").document(app_id)
        snap = ref.get()
        if not snap.exists:
            return None
        steps = [{"id": s.id, **s.to_dict()} for s in ref.collection("steps").stream()]
        steps.sort(key=lambda s: s["id"])
        return {"id": app_id, **snap.to_dict(), "steps": steps}

    def record_decision(self, app_id, target, actor, actor_uid, reason, now,
                        decision, decision_doc, loan_note) -> dict:
        """One transaction: re-check the state machine, update the application and create
        decisions/{auto-id}. Either all of it is stored or none of it."""
        db, fs = self._db, self._fs
        app_ref = db.collection("applications").document(app_id)
        decision_ref = db.collection("decisions").document()

        @fs.transactional
        def _record(tx) -> dict:
            snap = app_ref.get(transaction=tx)
            if not snap.exists:
                raise NotFound(app_id)
            doc = snap.to_dict()
            check_transition(Status(doc["status"]), target, actor, reason)
            if target != Status.UNDERWRITER_APPROVED:
                check_mint_claim(doc, now)  # KI-12: an approval is minting right now
            entry = history_entry(target, now, actor_uid, actor, reason).to_dict()
            changes = {"status": target.value,
                       "statusHistory": [*doc.get("statusHistory", []), entry],
                       "decision": decision, "updatedAt": now}
            if loan_note is not None:
                changes["loanNote"] = loan_note
            if doc.get("mintClaim") is not None:
                changes["mintClaim"] = None
            tx.set(decision_ref, decision_doc)
            tx.update(app_ref, changes)
            return {"id": app_id, **doc, **changes}

        return _record(db.transaction())

    def claim_for_mint(self, app_id, uid, now) -> None:
        """KI-12, one transaction: re-read the application, re-check that approval is
        allowed and that no other claim is active, then set mintClaim = {by, at}. Two
        parallel claims conflict on the same document, so only one of them can succeed."""
        db, fs = self._db, self._fs
        ref = db.collection("applications").document(app_id)

        @fs.transactional
        def _claim(tx) -> None:
            snap = ref.get(transaction=tx)
            if not snap.exists:
                raise NotFound(app_id)
            doc = snap.to_dict()
            check_transition(Status(doc["status"]), Status.UNDERWRITER_APPROVED,
                             Actor.UNDERWRITER)
            check_mint_claim(doc, now)
            tx.update(ref, {"mintClaim": {"by": uid, "at": now}})

        _claim(db.transaction())

    def release_mint_claim(self, app_id, uid) -> None:
        """After a failed mint, one transaction: clear the claim if it is still this user's."""
        db, fs = self._db, self._fs
        ref = db.collection("applications").document(app_id)

        @fs.transactional
        def _release(tx) -> None:
            snap = ref.get(transaction=tx)
            if snap.exists and ((snap.to_dict() or {}).get("mintClaim") or {}).get("by") == uid:
                tx.update(ref, {"mintClaim": None})

        _release(db.transaction())

    def list_decisions(self, app_id: str) -> list[dict]:
        q = self._db.collection("decisions").where(
            filter=self._fs.FieldFilter("applicationId", "==", app_id))
        return [{"id": s.id, **s.to_dict()} for s in q.stream()]

    def get_user(self, uid: str) -> dict | None:
        snap = self._db.collection("users").document(uid).get()
        return {"id": snap.id, **snap.to_dict()} if snap.exists else None

    def assign_broker(self, app_id, broker_id, now) -> dict:
        """US-304, one transaction: applications/{id}.brokerId + the brokerId copy on every
        decisions/{id} of this application (the decisions rule reads that copy)."""
        db, fs = self._db, self._fs
        app_ref = db.collection("applications").document(app_id)
        decisions_q = db.collection("decisions").where(
            filter=fs.FieldFilter("applicationId", "==", app_id))

        @fs.transactional
        def _assign(tx) -> dict:
            snap = app_ref.get(transaction=tx)  # all reads before any write
            if not snap.exists:
                raise NotFound(app_id)
            decision_refs = [d.reference for d in tx.get(decisions_q)]
            changes = {"brokerId": broker_id, "updatedAt": now}
            tx.update(app_ref, changes)
            for ref in decision_refs:
                tx.update(ref, {"brokerId": broker_id})
            return {"id": app_id, **snap.to_dict(), **changes}

        return _assign(db.transaction())

    def record_chain_status(self, app_id, target, actor, actor_uid, reason, now,
                            chain_status, tx_hash) -> dict:
        """US-323, one transaction: re-check the state machine, then status + history +
        loanNote.chainStatus + loanNote.chainStatusTxHash (other loanNote fields untouched)."""
        db, fs = self._db, self._fs
        ref = db.collection("applications").document(app_id)

        @fs.transactional
        def _record(tx) -> dict:
            snap = ref.get(transaction=tx)
            if not snap.exists:
                raise NotFound(app_id)
            doc = snap.to_dict()
            check_transition(Status(doc["status"]), target, actor, reason)
            entry = history_entry(target, now, actor_uid, actor, reason).to_dict()
            history = [*doc.get("statusHistory", []), entry]
            tx.update(ref, {"status": target.value, "statusHistory": history,
                            "loanNote.chainStatus": chain_status,
                            "loanNote.chainStatusTxHash": tx_hash, "updatedAt": now})
            note = {**doc["loanNote"], "chainStatus": chain_status,
                    "chainStatusTxHash": tx_hash}
            return {"id": app_id, **doc, "status": target.value, "statusHistory": history,
                    "loanNote": note, "updatedAt": now}

        return _record(db.transaction())

    def record_payment(self, app_id, payment_id, doc, now) -> dict:
        """US-151, one transaction: payments/{paymentId} (create) + applications/{id}.payment.
        Same payment again: returns the stored record, writes nothing. Another payment
        already recorded: AlreadyPaid, nothing written."""
        from .payments import AlreadyPaid
        db, fs = self._db, self._fs
        app_ref = db.collection("applications").document(app_id)
        pay_ref = db.collection("payments").document(payment_id)

        @fs.transactional
        def _record(tx) -> dict:
            snap = app_ref.get(transaction=tx)  # all reads before any write
            pay_snap = pay_ref.get(transaction=tx)
            if not snap.exists:
                raise NotFound(app_id)
            payment = snap.to_dict().get("payment") or {}
            if payment.get("status") == "paid":
                if payment.get("paymentId") == payment_id and pay_snap.exists:
                    return {"id": payment_id, **pay_snap.to_dict()}
                raise AlreadyPaid(f"Application {app_id} is already paid.")
            tx.create(pay_ref, doc)
            tx.update(app_ref, {"payment": {"status": "paid", "paymentId": payment_id},
                                "updatedAt": now})
            return {"id": payment_id, **doc}

        return _record(db.transaction())

    def get_payment(self, payment_id: str) -> dict | None:
        snap = self._db.collection("payments").document(payment_id).get()
        return {"id": snap.id, **snap.to_dict()} if snap.exists else None
