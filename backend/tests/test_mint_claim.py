"""KI-12 (D8): claim before minting, so two decisions at the same moment cannot both mint.

Uses the in-memory repository and a FakeChain whose mint takes ~0.2 s, with real parallel
requests from two threads. The Firestore version of claim_for_mint is tested against the
emulator in test_firestore_repository.py.
"""

import threading
import time
from datetime import UTC, datetime, timedelta

from test_mint_on_approval import UNDERWRITER, decide, make, submitted

from app.chain import FakeChain

UNDERWRITER_2 = {"Authorization": "Bearer dev:uw-sean:underwriter"}


class SlowChain(FakeChain):
    """Counts mint_loan calls; each one takes ~0.2 s and signals when it has started."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.mint_calls = 0
        self.minting = threading.Event()
        self._count_lock = threading.Lock()

    def mint_loan(self, *args, **kwargs):
        with self._count_lock:
            self.mint_calls += 1
        self.minting.set()
        time.sleep(0.2)
        return super().mint_loan(*args, **kwargs)


def _parallel(*calls):
    """Run each call in its own thread, all released at the same moment; return results."""
    barrier = threading.Barrier(len(calls))
    results = [None] * len(calls)

    def run(i, call):
        barrier.wait()
        results[i] = call()

    threads = [threading.Thread(target=run, args=(i, c)) for i, c in enumerate(calls)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10)
    return results


def _code(response):
    return response.json()["error"]["code"]


def test_two_parallel_approvals_mint_once():
    client, repo, chain = make(chain=SlowChain())
    app_id = submitted(client)
    results = _parallel(lambda: decide(client, app_id, "underwriter_approved"),
                        lambda: decide(client, app_id, "underwriter_approved",
                                       headers=UNDERWRITER_2))
    assert chain.mint_calls == 1 and len(chain.loans) == 1
    assert sorted(r.status_code for r in results) == [200, 409]
    loser = next(r for r in results if r.status_code == 409)
    assert _code(loser) == "decision_in_progress"
    stored = repo.get_application(app_id)
    assert stored["status"] == "underwriter_approved"
    assert stored["loanNote"]["tokenId"] == 1 and stored["mintClaim"] is None


def test_double_click_by_the_same_underwriter_mints_once():
    client, _, chain = make(chain=SlowChain())
    app_id = submitted(client)
    results = _parallel(lambda: decide(client, app_id, "underwriter_approved"),
                        lambda: decide(client, app_id, "underwriter_approved"))
    assert chain.mint_calls == 1
    assert sorted(r.status_code for r in results) == [200, 409]


def test_decline_while_minting_is_409_and_approval_wins():
    client, repo, chain = make(chain=SlowChain())
    app_id = submitted(client)
    approve = threading.Thread(
        target=lambda: decide(client, app_id, "underwriter_approved"))
    approve.start()
    assert chain.minting.wait(5)  # the approval holds the claim and is minting
    r = decide(client, app_id, "declined", "LTV too high", headers=UNDERWRITER_2)
    approve.join(10)
    assert r.status_code == 409 and _code(r) == "decision_in_progress"
    stored = repo.get_application(app_id)
    assert stored["status"] == "underwriter_approved" and stored["loanNote"]["tokenId"] == 1
    assert chain.mint_calls == 1


def test_conditional_approval_while_minting_is_409():
    client, _, chain = make(chain=SlowChain())
    app_id = submitted(client)
    approve = threading.Thread(
        target=lambda: decide(client, app_id, "underwriter_approved"))
    approve.start()
    assert chain.minting.wait(5)
    r = decide(client, app_id, "conditionally_approved", "Needs payslips",
               headers=UNDERWRITER_2)
    approve.join(10)
    assert r.status_code == 409 and _code(r) == "decision_in_progress"


def test_parallel_approve_and_decline_final_state_matches_the_mint():
    for _ in range(5):  # either may win; the result must always be consistent
        client, repo, chain = make(chain=SlowChain())
        app_id = submitted(client)
        results = _parallel(
            lambda c=client, a=app_id: decide(c, a, "underwriter_approved"),
            lambda c=client, a=app_id: decide(c, a, "declined", "LTV too high",
                                              headers=UNDERWRITER_2))
        assert sorted(r.status_code for r in results) == [200, 409]
        stored = repo.get_application(app_id)
        assert chain.mint_calls <= 1 and len(chain.loans) == chain.mint_calls
        if stored["status"] == "underwriter_approved":
            assert chain.mint_calls == 1 and stored["loanNote"]["tokenId"] == 1
        else:
            assert stored["status"] == "declined"
            assert chain.mint_calls == 0 and stored["loanNote"] is None


def test_claim_older_than_5_minutes_is_taken_over():
    client, repo, chain = make()
    app_id = submitted(client)
    old = datetime.now(UTC) - timedelta(minutes=6)
    repo._apps[app_id]["mintClaim"] = {"by": "uw-crashed", "at": old}  # abandoned request
    r = decide(client, app_id, "underwriter_approved")
    assert r.status_code == 200 and len(chain.loans) == 1
    assert repo.get_application(app_id)["mintClaim"] is None


def test_claim_younger_than_5_minutes_blocks_and_nothing_is_minted():
    client, repo, chain = make()
    app_id = submitted(client)
    recent = datetime.now(UTC) - timedelta(minutes=4)
    repo._apps[app_id]["mintClaim"] = {"by": "uw-sean", "at": recent}
    for to, reason in [("underwriter_approved", None), ("declined", "LTV too high")]:
        r = decide(client, app_id, to, reason)
        assert r.status_code == 409 and _code(r) == "decision_in_progress"
    assert chain.loans == {} and repo.get_application(app_id)["status"] == "ai_deliberated"


def test_mint_failure_releases_the_claim_so_approve_works_again():
    """KI-31 behaviour unchanged: 502 mint_failed, status unchanged, click Approve again."""
    chain = FakeChain(fail_on="mint")
    client, repo, _ = make(chain=chain)
    app_id = submitted(client)
    r = decide(client, app_id, "underwriter_approved")
    assert r.status_code == 502 and _code(r) == "mint_failed"
    stored = repo.get_application(app_id)
    assert stored["status"] == "ai_deliberated" and stored["mintClaim"] is None
    chain.fail_on = None
    r = decide(client, app_id, "underwriter_approved")
    assert r.status_code == 200 and len(chain.loans) == 1


def test_audit_failure_also_releases_the_claim():
    client, repo, _ = make(chain=FakeChain(fail_on="audit"))
    app_id = submitted(client)
    assert decide(client, app_id, "underwriter_approved").status_code == 502
    assert repo.get_application(app_id)["mintClaim"] is None


def test_release_failure_is_logged_and_still_502(caplog):
    client, repo, _ = make(chain=FakeChain(fail_on="mint"))

    def broken_release(app_id, uid):
        raise RuntimeError("Firestore down")

    repo.release_mint_claim = broken_release
    app_id = submitted(client)
    r = decide(client, app_id, "underwriter_approved")
    assert r.status_code == 502 and _code(r) == "mint_failed"
    assert "Could not release the mint claim" in caplog.text


def test_mint_claim_is_not_in_the_api_response():
    client, _, _ = make()
    app_id = submitted(client)
    body = decide(client, app_id, "underwriter_approved").json()
    assert "mintClaim" not in body
    assert "mintClaim" not in client.get(f"/applications/{app_id}", headers=UNDERWRITER).json()
