# Known issues (US-607)

Functions that do not work fully to specification at the end of Sprint 3. Each issue has a
description, a severity, the story it affects, an owner and a workaround where there is one.
Fixed issues are removed from the open lists, not struck through. Issues fixed after the
supervisor feedback of 8 Dec 2026 are recorded, with how each fix was verified, in the last section.

Checked against `develop` on 29 Nov 2026; Core and mobile rows updated on 10 Dec 2026; KI-33, KI-42, KI-43 and the supervisor point 7 row updated on 18 Dec 2026. Sources: Core known issues (`docs/sprint2/core-sprint2.md`
section e, `docs/sprint3/core-sprint3.md` section f), the AI stories, and the end-to-end test
(`docs/e2e/README.md`).

**Severity**

- **High:** the main scenario (apply → AI decides → approve → loan note → audit check) can fail,
  or a wrong result can be shown.
- **Medium:** the function works, but with a limitation or a manual workaround.
- **Low:** rare, cosmetic, demo data only, or developer only.

## AI committee and models

| ID | Description | Severity | Story | Owner | Workaround |
|---|---|---|---|---|---|
| KI-01 | Market research and the underwriting strategist both use Gemini. If Gemini is down (503) or over the free-key limit (429), the committee fails and the application stays `applied`. The client retries once with no pause, and there is no second provider. | High | US-421, US-414 | AI | Run with `AL_COMMITTEE_MODE=stub`, or retry later |
| KI-02 | A provider error during the market research figure extraction stops the whole committee, while a failed search or an unreadable answer falls back to the saved figures. | Medium | US-413 | AI | As KI-01 |
| KI-03 | When the committee fails, nothing runs it again: the application stays `applied` and the borrower sees "Pending". The error is logged with the application ID. | Medium | US-313, US-414 | Core + AI | Submit the application again |
| KI-04 | The valuation model (`gbr-2`) is trained on 7,443 real Daft.ie for-sale listings from 2024 (Kaggle export, cleaned by `ai/valuation/daft.py`). These are asking prices, not sale prices: the PPR has sale prices but no floor area or BER. Test MAPE is 25.8% (county-median baseline 44.0%), and the low/high range is wide (0.67x to 1.42x). A1 has only 22 listings, so very good BERs are less reliable. | Medium | US-401, US-402 | AI | The estimate is a guide; the underwriter decides |
| KI-05 | Market figures: the agent takes the number written in the search snippets, which is not always the newest release (for example August instead of September). The saved fallback figures in `ai/research/fallback.toml` are updated by hand and get old. | Low | US-413 | AI | Every figure is stored with its source and date |
| KI-06 | The approval likelihood is a fixed rule from LTI, LTV and DTI, not calibrated on real lending outcomes. | Low | US-405 | AI | Labelled "indicative only" wherever it is shown |
| KI-07 | The valuation agent runs a local model (`llama3.2:3b`) on CPU, so one committee run takes about 2–3 minutes. | Low | US-421 | AI | — |
| KI-08 | The end-to-end test needs Docker and LLM keys, so CI does not run it; it is run by hand before each review. | Low | US-605 | All | See `docs/e2e/README.md` |
| KI-43 | No end-to-end report with the real AI agents (`--agents`) on the final version: every report in `docs/e2e/` used the stub committee, and the latest one the previous valuation model (gbr-1). The valuation agent needs Ollama with `llama3.2:3b` on the host (KI-07), and Ollama could not be installed on the machine used on 18 Dec 2026. The agents are covered by the `ai` unit tests, and `docs/e2e/README.md` records that the same 8 steps passed with the AI agents on 29 Nov (AL-2026-0125, checked by hand), but the whole scenario has not been recorded with `--agents` on the final version. | Medium | US-605 | AI | Run `scripts/e2e_main_scenario.py --agents` on a fresh stack as in `docs/e2e/README.md` and commit the report |

## Core: API, database, blockchain

| ID | Description | Severity | Story | Owner | Workaround |
|---|---|---|---|---|---|
| KI-09 | Base APR mismatch (decision D6, open): the calculation module uses 4.00% for metrics and repayments; the loan note default is 3.90% (`AL_DEFAULT_APR_BPS`). | Medium | US-410, US-321 | Core + AI | — |
| KI-10 | If the chain write succeeds and the Firestore write then fails (approval, funded or closed), the chain is ahead of Firestore. Logged at CRITICAL with the application ID, tokenId and tx hashes; not repaired automatically. After an approval, the `mintClaim` then stays for 5 minutes, so nobody can mint a second token for it straight away (`409 decision_in_progress`). | Medium | US-321, US-323 | Core | Repair by hand from the log |
| KI-11 | If the mint succeeds but `recordAudit` fails, the token has no audit hash and the audit check reports `matches: false`. Logged as orphaned. | Medium | US-331, US-332 | Core | — |
| KI-13 | After the ABI change, an old `contracts/deployments/local.json` gives `mint_failed` until the contract is deployed again. | Low | US-321, US-341 | Core | `docker compose up --build` |
| KI-14 | Applications created before US-501 have `greenIncentive: null`. | Low | US-501 | Core | Only older demo data is affected |
| KI-15 | Seed data: step timestamps in the stub deliberation use the real time, not the back-dated seed time; `riskTier` is set by hand (open decision, `docs/data-model.md` §5). | Low | US-604 | Core | — |
| KI-16 | Seed data and backend tests use the stub committee (`isStub: true`), not the AI agents. | Low | US-604, US-414 | Core | Clients label stub results as placeholder advice |
| KI-17 | Nothing moves an application to `funded` automatically; paying the appraisal fee does not change the status. | Low | US-323, US-151 | Core | The underwriter sets `funded` |
| KI-18 | Revoked or disabled Firebase users are rejected only when their ID token expires (revocation is not checked). | Low | US-312 | Core | Tokens expire after one hour |
| KI-40 | The audit record changed to v2 (borrower, buyer type, financials, property added). Loan notes minted with the v1 record give `matches: false` in the audit check. No v1 compatibility (the chain is local). | Low | US-331, US-332 | Core | Re-seed: `python scripts/seed_emulator.py --chain` |
| KI-41 | The seed's loan/deposit values fit their W-02 stories only for the current valuation model (gbr-2). A retrained model changes every estimate, so the story check may then stop the seed. | Low | US-604 | Core | Run `seed_emulator.py --check-only` after a model change; adjust loan/deposit only |

## Payments (US-151)

| ID | Description | Severity | Story | Owner | Workaround |
|---|---|---|---|---|---|
| KI-19 | There is no Stripe webhook: if the app closes after the payment succeeds and before it is confirmed, Stripe has the money but Firestore does not. | Medium | US-151 | Mobile + Core | Confirm is safe to repeat; the app retries it on next open |
| KI-20 | Two payments started in parallel and both paid: one is recorded, the other gets 409 and a WARNING log; the refund is manual. | Low | US-151 | Core | Refund in the Stripe dashboard |

## Mobile app and web portal

| ID | Description | Severity | Story | Owner | Workaround |
|---|---|---|---|---|---|
| KI-22 | There is no standalone audit-hash check screen (W-05). The on-chain check runs only when the audit pack is downloaded, and the result shows after that (badge and pack). | Medium | US-253 | Web | Download the pack to see the check |
| KI-23 | The agent agreement card only shows verdicts the committee records. With the stub committee, and for Market research, it says "not available". Tested with verdicts set by hand, not with the real AI committee. | Medium | US-232 | Web | Run with `AL_COMMITTEE_MODE=agents` |
| KI-24 | No automated tests for the web portal; it was tested by hand and with `npm run build`. | Medium | all web stories | Web | — |
| KI-25 | Replies to borrower messages work from the loan file only. There's no unread indicator or notification, and the whole thread loads at once with no paging. | Low | US-255 | Web | — |
| KI-26 | The audit pack shows the approver as a user ID, not a name, and the PDF is plain text. | Low | US-253 | Web | — |
| KI-27 | The stress test runs when the page opens and on "Run again", not live. Borrower names come from the queue data. | Low | US-241 | Web | Click "Run again" |
| KI-28 | Risk tier shows "—" for new applications, because nothing sets it yet (open decision in the data model). | Low | US-212 | Web + Core | — |
| KI-29 | Older seed applications have no stored metrics or decision, so the loan file shows "not checked" and no Audit pack card, for example AL-2026-0104. | Low | US-221, US-253 | Web + Core | Use freshly created applications |
| KI-30 | The API only allows the web app on exactly `http://localhost:5173`, so it must run on that port. | Low | US-201 | Web + Core | `npm run dev -- --strictPort` |
| KI-31 | Approving waits while the loan note is minted (the queue shows "Minting loan note…"). If it fails (502 `mint_failed`), the status stays unchanged and the underwriter has to click Approve again; there's no automatic retry. | Low | US-251 | Web + Core | Click Approve again |
| KI-33 | The server address is not in the code: each machine sets `server.ip` in `mobile/AL-Mobile/local.properties` (not committed). If it isn't set, the app uses `10.0.2.2`, which did not reach the emulators in our tests, so `server.ip` should be set to the PC's IPv4 address. The app also allows plain HTTP. Local demo only. | Low | US-102, US-111, US-112, US-121 | Mobile | Set `server.ip=<PC's IPv4 address>` in `local.properties`, then rebuild |
| KI-34 | Only tested on one Android emulator (Android 17, API 37). Not tested on a real phone or on Android 10–16, although the app supports Android 10 (API 29) and up. | Low | All mobile stories | Mobile | — |
| KI-35 | Only unit tests for the logic; there are no automated UI tests. Screens were tested by hand. | Low | All mobile stories | Mobile | — |
| KI-36 | The loan note card was tested with a loan note added by hand in the emulator, not with a real mint (`seed_emulator.py --chain`). | Low | US-133 | Mobile | — |
| KI-37 | In the borrower chat, staff are shown by role ("Your broker" or "Lending officer"), not by name. | Low | US-141 | Mobile | — |
| KI-38 | After a support request or review the borrower sees the reference or thank-you, but the app has no list of their past requests or reviews. | Low | US-161, US-162 | Mobile | Staff see them in Firestore |
| KI-39 | The fee payment was tested end to end with real Stripe test keys (4242 card, "paid" shown, button hidden), but the confirm retry after the app closes mid-payment (see KI-19) was not tested by hand. | Low | US-151 | Mobile | Confirm is safe to repeat |

## Fixed after supervisor feedback (8 Dec 2026)

| ID | Was | Fix | Owner | How it was verified |
|---|---|---|---|---|
| KI-12 | Two approvals at exactly the same moment could both mint; only one status change won, so the other token was orphaned (KI-10). Low; US-251, US-321. | Before minting, the approval takes a claim (`applications/{id}.mintClaim`) in one transaction. Any other decision while the claim is active gets `409 decision_in_progress`; the decision transaction clears it; a failed mint releases it (KI-31 unchanged). Commit 072c7a9. | Core (Artur) | 11 unit tests with real parallel threads (`backend/tests/test_mint_claim.py`, 20 runs in a row without a failure) + a Firestore emulator transaction test. Without the claim the parallel test shows 2 mints. Docker stack, 10 Dec: two simultaneous approvals for AL-2026-0117 (curl) gave one 200 (token 4) and one 409 `decision_in_progress`; token 5 did not exist; no CRITICAL log |
| KI-32 | The password boxes on Register and Login showed the password as it was typed. Medium; US-101, US-102. | `ui/PasswordField.kt`: hidden by default, Show/Hide button, password keyboard, single line; used for Login password, Register password and confirm. Commit 715602e. | Mobile (Eoin) | Code review on 10 Dec (no other password inputs in the app); `./gradlew assembleDebug testDebugUnitTest`: build successful, 72 unit tests passed |
| KI-33 (changed) | The API and emulator address was hard-coded to `192.168.0.50` in `RetrofitClient.kt` and `FirebaseConfig.kt`, so each machine had to edit code. Medium. | The address comes from `server.ip` in `mobile/AL-Mobile/local.properties` (git-ignored) through `BuildConfig.SERVER_IP` (RetrofitClient, FirebaseConfig for Auth and Firestore). Commit 715602e. Still open as KI-33 (Low): without `server.ip` the `10.0.2.2` default did not reach the emulators. | Mobile (Eoin) | Code review on 10 Dec: no IP literal left in mobile Kotlin, Gradle or XML except the documented `10.0.2.2` default; `local.properties` ignored and not tracked; generated `BuildConfig.SERVER_IP` checked; build and 72 unit tests passed |
| KI-37 (changed) | Borrower chat was tested with the seeded thread and messages added in the emulator UI, not end to end with portal replies (US-255). Low; US-141. | Tested end to end: a reply sent from the web portal shows in the app chat straight away, with no refresh. Still open as KI-37 (Low): staff are shown by role, not by name. | Mobile (Eoin) | Docker stack, 18 Dec: Aoife's chat open in the app, rachel sent a reply from the loan file, it appeared in the app at once as "Lending officer" (TC-255-05) |
| KI-42 | The web queue asked for a written reason to approve a loan above the 90% LTV limit, but the API did not check it: a direct `POST /applications/{id}/status` to `underwriter_approved` with no reason still succeeded. Low; US-252. | `lifecycle.check_ltv_override`, called in `decisions.apply_decision` before the mint claim: approving with `metrics.checks.ltvOk == false` (the calculation module's own check, no LTV maths in the backend) and no reason gives `422 reason_required`; nothing is minted and the status is unchanged. | Core (Taras) | 14 unit test cases in `backend/tests/test_lifecycle.py` and 2 API tests in `backend/tests/test_api.py` (LTV 91.1% without a reason: 422, no loan note, no mint claim; with a reason: approved, reason stored); backend suite 507 passed |
| — (supervisor point 7) | `LoginScreen.kt` still had `AuthEmulatorConnectivityTest`, a Sprint 1 debug helper behind a "Test Emulator/API Connectivity" button. Low; US-102. | Helper and button removed (121 lines). Commit 80d7481. | Mobile (Eoin) | 18 Dec, `develop` @ 808af83: `grep -rn AuthEmulatorConnectivityTest mobile/` finds nothing; `assembleDebug testDebugUnitTest`: build successful, 72 unit tests passed |
