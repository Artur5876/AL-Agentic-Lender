# AL: Agentic Lender — Sprint 3, Core stories (Group 11)

Owner: Core lead (backend, database, blockchain). This file covers **only** the Core stories
US-304, US-332, US-501, US-323, US-604 and the housekeeping stories US-341, US-601, US-602, US-603.
The other owners document their own stories. Story points are in `AL_Product_Backlog_v1.1`.

All results below come from runs on **28–29 Nov 2026** on the Core branches
`core/us-304-broker-assignment` (merged into develop as `d13e900`), then the stacked branches
`core/us-602-603-housekeeping` → `core/us-332-audit-check` → `core/us-501-green-incentive` →
`core/us-323-chain-status` → `core/us-604-demo-data` (`36c58c6`). Machine: Python 3.13, Node 20
(CI uses Node 22), Java 21, Docker 26.1 with Compose 2.26. Unlike Sprint 2, **Docker was
verified** this sprint (section b).

## a) Sprint backlog — Core rows

| ID | Title | Jira | Status | Reason |
|---|---|---|---|---|
| US-304 | Assign each application to a broker | AL-31 | **Done** | Endpoint + rules for the Sprint 3 collections; tested (backend + rules) |
| US-332 | Check a stored decision against the chain | AL-39 | **Done** | `GET /applications/{id}/audit-check`; tamper detection shown live in Docker |
| US-501 | Green Mortgage Smart Incentive | AL-52 | **Done (Core side)** | Contract applies 25 bps for BER B3 or better; backend preview + final rate. Display is US-502 (Mobile/Web) |
| US-323 | On-chain loan-note status follows the application | AL-37 | **Done** | `setStatus` forward only; funded/closed update chain then Firestore; shown live in Docker |
| US-604 | Synthetic demo data | AL-57 | **Done** | Seed goes through backend code; `--chain` gives real loan notes that pass the audit check |
| US-341 | One-command start | AL-40 | **Done** | `docker compose up --build` starts emulators, anvil, contract deploy, API (verified 29 Nov) |
| US-601 | Shared GitHub repository | AL-54 | **Done** | In use since Sprint 1 |
| US-602 | Automatic tests on GitHub | AL-55 | **Done** | CI now also runs Hardhat tests and mobile unit tests (6 jobs) |
| US-603 | Keep keys out of GitHub | AL-56 | **Done** | `.gitignore` for keys and bytecode, 18 tracked `.pyc` removed, `.env.example` updated |
| US-241 | Portfolio stress test (backend for W-06) | AL-23 | **Done (Core side)** | `POST /stress-test`, calc module at +0/+100/+200/+300 bps, writes nothing. Page is W-06 (Web) |
| US-151 | Fast-track appraisal fee (backend for M-06) | AL-11 | **Done (Core side)** | Two endpoints, Stripe test mode, backend checks the PaymentIntent before writing; tested with the fake provider, the Firestore emulator and live against Stripe test mode (29 Nov). Screen is M-06 (Mobile) |

"Done" means the acceptance criteria pass in the tests below. The GitHub Actions run itself is
seen on the pull request, not here.

## b) Overall test results (29 Nov 2026, branch `core/us-604-demo-data`)

| Suite | Command | Result |
|---|---|---|
| Backend unit + API | `cd backend && .venv/bin/python -m pytest -q` | **371 passed, 11 skipped** (skipped = emulator/chain tests, run below) |
| Backend with Firestore + Auth emulators | `cd firebase && npx firebase emulators:exec --only firestore,auth --project demo-al-group11 "cd ../backend && .venv/bin/python -m pytest -q"` | **377 passed, 5 skipped** (the 5 = real-chain tests) |
| Backend vs real chain | Docker anvil + deployed LoanNote, `AL_TEST_CHAIN=1 pytest -q tests/test_chain_web3.py` | **5 passed** |
| Contracts | `cd contracts && npm test` | **33 passing** (19 at the start of the sprint) |
| Firestore rules | `cd firebase && npm run test:rules` | **88 pass, 0 fail** |
| Mobile unit tests (CI job check, not a Core story) | `cd mobile/AL-Mobile && bash ./gradlew testDebugUnitTest` | 31 tests, 0 failures (28 Nov) |
| AI module (regression, not a Core story) | `cd ai && pytest -q` | 141 passed |

**End-to-end run in Docker** (`docker compose down -v`, `docker compose up --build -d`, then
`scripts/seed_emulator.py --chain`; API in `AL_AUTH_MODE=firebase`, `AL_REPOSITORY=firestore`,
`AL_CHAIN_MODE=web3`; real ID token for `rachel@example.com` from the Auth emulator):

| # | Step | Result |
|---|---|---|
| 1 | Stack starts | Pass: anvil healthy, `deploy` exited 0 (LoanNote at `0x5FbDB…0aa3`, `MINTER_ROLE` granted), API `/health` ok |
| 2 | Seed with `--chain` | Pass: AL-2026-0115 token 1 `minted`, -0108 token 2 `funded`, -0099 token 3 `closed` (aprBps 365) |
| 3 | `GET /applications/AL-2026-0115/audit-check` | Pass: `matches: true`, recomputed = stored = on-chain = `0474fec7…d44b` |
| 4 | Edit `metrics.ltv` 0.75 → 0.5 in the emulator, check again | Pass: `matches: false` (recomputed `26f6e8de…` ≠ on-chain `0474fec7…`) |
| 5 | Restore 0.75, check again | Pass: `matches: true` |
| 6 | `POST …/status {"to":"funded"}` | Pass: `loanNote.chainStatus: funded` + `chainStatusTxHash`; on-chain `getLoan(1).status` 0 → 1 |
| 7 | `POST …/status {"to":"closed"}` | Pass: `chainStatus: closed`; on-chain status 1 → 2; Firestore `status: closed`, `chainStatus: closed` |
| 8 | audit-check after closing | Pass: `matches: true`, `chainStatus` = `onChainStatus` = `closed` |
| 9 | closed → funded | Pass: 409 `invalid_transition` |
| 10 | `getLoan(3)` (AL-2026-0099, BER B3) | Pass: `aprBps 365`, `baseAprBps 390`, `berIndex 5`, status 2 |

**Re-run after the supervisor feedback fixes (10 Dec 2026, `develop` @ 1ee457c):**

| Suite | Result |
|---|---|
| Backend unit + API (`pytest -q`) | **491 passed, 14 skipped** |
| Backend with the Firestore emulator (`test_firestore_repository.py`, `test_stress_test.py`) | **21 passed** (separate emulator on port 8185, run during Step 3) |
| Backend vs real chain (`AL_TEST_CHAIN=1 … -W error::UserWarning tests/test_chain_web3.py`, Docker anvil) | **5 passed** |
| AI module (`cd ai && pytest -q`) | 182 passed |
| Contracts (`npm test`) | 33 passing |
| Firestore rules (`node --test tests/rules.test.mjs` under the emulator) | **88 pass, 0 fail** |
| Mobile (`./gradlew assembleDebug testDebugUnitTest`, review of 715602e) | Build successful, 72 tests, 0 failures |
| Docker: `down -v`, `up --build -d`, `seed_emulator.py --chain` | Story check all ok (gbr-1); tokens 1–3 for -0115 / -0108 / -0099; every valuation from gbr-1 |
| Docker: audit check and tampering | TC-332-14, TC-332-15: Pass |
| Docker: two simultaneous approvals for AL-2026-0117 | TC-321-15: Pass |
| `scripts/e2e_main_scenario.py` | **8/8 PASS** (`docs/e2e/2026-12-10-2244.md`) |

## c) Use cases (one per feature)

### UC-F3.1 Assign an application to a broker (US-304)

- **Actors:** borrower (at submission), underwriter (later). **Precondition:** the broker exists in
  `users/{uid}` with role `broker`.
- **Main flow:** 1. Borrower submits an application, optionally with `brokerId`. 2. The API checks
  that the UID is a broker (else the configured default broker is used when none is given).
  3. Later an underwriter calls `POST /applications/{id}/broker {brokerId}`. 4. The API updates
  `applications/{id}.brokerId` and the `brokerId` copy on its `decisions` in one transaction.
- **Alternatives:** UID is not a broker → 400 `bad_broker`, nothing saved. Caller is not an
  underwriter → 403. Unknown application → 404.
- **Postcondition:** only the new broker can read the application and its message thread.

### UC-F3.4 Check a stored decision against the chain (US-332)

- **Actors:** underwriter, or the assigned broker. **Precondition:** the application was approved,
  so it has a loan note and an on-chain audit hash.
- **Main flow:** 1. Actor calls `GET /applications/{id}/audit-check`. 2. The API rebuilds the audit
  record from Firestore now (decision, metrics, valuation, credit memo) and hashes it with the
  unchanged US-331 code. 3. It reads `getAuditHash(tokenId)` from LoanNote. 4. It returns the three
  hashes and `matches`.
- **Alternatives:** no loan note → 409 `not_minted`. Chain unreachable → 502 `chain_unavailable`.
  Borrower → 403; other broker → 404.
- **Postcondition:** nothing is written. `matches: false` means a stored field changed after approval.

### UC-F5.1 Green mortgage discount (US-501)

- **Actors:** borrower (submits), underwriter (approves), LoanNote contract.
- **Main flow:** 1. Borrower submits with the property's BER. 2. The API stores
  `greenIncentive {qualifies, ber, discountBps, baseAprBps, aprBps}` as a preview. 3. Underwriter
  approves. 4. The API mints with the base APR (390) and the BER index. 5. The contract takes 25 bps
  off when the BER is B3 or better, stores both rates and emits `GreenDiscountApplied`. 6. The API
  stores the final `loanNote.aprBps` read from the `LoanMinted` event.
- **Alternatives:** BER C1 or worse → no discount, rate 390. Invalid BER index or a rate that would
  reach 0 → contract reverts, approval returns 502 `mint_failed`, status unchanged.
- **Postcondition:** the green rate is enforced on-chain; LTI/LTV/DTI metrics are not recomputed.

### UC-F3.3 On-chain status follows the application (US-323)

- **Actors:** underwriter, LoanNote contract. **Precondition:** application is
  `underwriter_approved` (or `funded`) and has a loan note.
- **Main flow:** 1. Underwriter posts `{"to":"funded"}` (later `"closed"`) to the status endpoint.
  2. The state machine allows the move. 3. The API calls `setStatus` on-chain. 4. One Firestore
  transaction writes the status, history, `loanNote.chainStatus` and `chainStatusTxHash`.
- **Alternatives:** no loan note → 409 `no_loan_note`. Chain call fails → 502 `chain_failed`, status
  unchanged. Move not allowed (skip, backwards, repeat, wrong role) → 409/403, chain never called.
- **Postcondition:** Firestore and the contract show the same status.

### UC-F6.2 Load synthetic demo data (US-604)

- **Actor:** a developer preparing a demo. **Precondition:** emulators running; for `--chain`,
  anvil running with LoanNote deployed and `AL_BORROWER_REF_SALT` set.
- **Main flow:** 1. Run `scripts/seed_emulator.py [--chain]`. 2. The script refuses unless both
  emulator variables are set and the project is `demo-*`, then wipes the emulators. 3. It creates 10
  users and 7 applications (one per status) through the backend code. 4. With `--chain`, the
  approved/funded/closed applications are minted and moved through the real approval and US-323
  paths. 5. It prints the logins and each application's status and loan note.
- **Alternatives:** no `--chain` → those three have `loanNote: null` and a warning is printed.
  Chain or salt missing with `--chain` → the script stops before writing anything.
- **Postcondition:** consistent demo data; audit check passes on the three minted applications.

## d) Per-story details

### US-304 Assign each application to a broker (Core)

- **Wire frame:** API only (no screen this sprint).
- **Design:** `brokerId` is optional in `POST /applications`; `_require_broker` checks
  `users/{uid}.role == "broker"` (only the Admin SDK can set roles). `POST /applications/{id}/broker`
  is underwriter-only; `repository.assign_broker` updates the application and the `brokerId` copy on
  its `decisions/` in one transaction (the decisions rule reads that copy). Firestore rules and tests
  were added for `messages`, `supportRequests`, `reviews` and `payments`.
- **Implementation notes:** written on 28 Nov (commit `2889e42`), merged into develop with the plan.
  The rules work also fixed message creation on a missing application. Results after the merge:
  backend 319 passed, 7 skipped.

| TC | Steps | Expected | Actual |
|---|---|---|---|
| TC-304-01 | Submit without `brokerId` (`test_submission_without_broker_uses_config_default`) | Config default broker stored | Pass |
| TC-304-02 | Submit with a chosen broker | That broker stored | Pass |
| TC-304-03 | Submit with a non-broker UID (unknown / borrower / underwriter) | 400 `bad_broker`, nothing saved | Pass (3 cases) |
| TC-304-04 | Underwriter reassigns (`test_underwriter_reassigns_and_access_follows`) | New broker can read, old broker gets 404 | Pass |
| TC-304-05 | Reassign an application with a decision | `brokerId` copy on `decisions/` updated | Pass (in-memory and Firestore emulator) |
| TC-304-06 | Borrower / broker assigns | 403 | Pass (3 cases) |
| TC-304-07 | No token / unknown application / non-broker / invalid body | 401 / 404 / 400 / 422 | Pass |
| TC-304-08 | Rules: messages, support requests, reviews, payments (allowed and denied cases, incl. old broker losing the thread after reassignment) | As in `firebase/tests/rules.test.mjs` | Pass (88 rules tests in total) |

### US-332 Check a stored decision against the chain (Core)

- **Wire frame:** W-05 (audit hash check). Also input for US-253 (audit pack, Web).
- **Design:** new module `backend/app/audit_check.py`. It calls the existing
  `build_audit_record(application, application["decision"], creditMemo)` and `audit_hash` (both
  unchanged, decision D1), then `chain.get_audit_hash(tokenId)` and, since US-323,
  `chain.get_loan_status(tokenId)`. Response: `{applicationId, tokenId, recomputedHash, storedHash,
  onChainHash, matches, chainStatus, onChainStatus, checkedAt}`. `matches` compares with the
  **on-chain** hash, because `storedHash` lives in Firestore and could be edited too.
- **Implementation notes:** writes nothing. Access uses `require_role(broker, underwriter)` then the
  same `can_read_application` rule as `GET /applications/{id}`. A Firestore-emulator round-trip test
  proves timestamps and numbers re-hash to the same value after storage.
- **Audit record v2 (10 Dec 2026, supervisor feedback F3, decision D7 replaces D1):** the record
  now also has `auditVersion: 2`, `borrowerId`, `borrowerName`, `buyerType` and the whole
  `financials` and `property` maps, so a change after approval to the loan amount, income, asking
  price or borrower is caught. Status, payment and loan-note fields stay out, so funded and closed
  loans still match. No v1 compatibility (KI-40). Commit 4cf57b0.

| TC | Steps | Expected | Actual |
|---|---|---|---|
| TC-332-01 | Approve, then check (`test_untouched_application_matches`) | `matches: true`, 3 hashes equal | Pass; also Docker step 3 |
| TC-332-02 | Assigned broker checks | 200, `matches: true` | Pass |
| TC-332-03 | Change `metrics.ltv` in storage | `matches: false`; stored hash still equals on-chain | Pass; also Docker step 4 |
| TC-332-04 | Change the deliberation `creditMemo` | `matches: false` | Pass |
| TC-332-05 | Check, compare repo and chain before/after | Nothing changed | Pass |
| TC-332-06 | Not approved / declined | 409 `not_minted` | Pass (2 cases) |
| TC-332-07 | Chain read raises | 502 `chain_unavailable` | Pass |
| TC-332-08 | Borrower (own application) | 403 | Pass |
| TC-332-09 | Unassigned broker / unknown ID | 404 | Pass |
| TC-332-10 | No token / 11 malformed tokens | 401 | Pass (added to the auth matrix) |
| TC-332-11 | Approve through `FirestoreRepository`, read back from the emulator | recomputed = stored, `matches: true` | Pass (re-run 10 Dec with record v2: Pass) |
| TC-332-12 | After approval change, one at a time: `financials.loanAmount`, `grossAnnualIncome`, `monthlyDebts`, `deposit`, `termYears`, `property.askingPrice`, `property.ber`, `borrowerId`, `borrowerName`, `buyerType` | `matches: false` each time; stored hash still equals on-chain | Pass (10 cases) |
| TC-332-13 | Approve → funded → closed, check after each | `matches: true`; `onChainStatus` follows | Pass |
| TC-332-14 | Docker, seeded with `--chain` (10 Dec): check -0115, -0108, -0099 | `matches: true` for all three | Pass |
| TC-332-15 | Docker: change -0115 `financials.loanAmount` 240000 → 250000 in the emulator, check, restore; then `borrowerName` | `false` after each change, `true` after each restore | Pass |

### KI-12 Claim before minting (US-251 / US-321, Core)

- **Design (10 Dec 2026, supervisor feedback F5, decision D8):** `claim_for_mint(app_id, uid, now)`
  in one Firestore transaction (in-memory: one lock) re-reads the application, re-checks that
  approval is allowed and that no `mintClaim` younger than 5 minutes exists, then sets
  `mintClaim: {by, at}`. `apply_decision` calls it before building the audit record and minting.
  `record_decision` refuses conditional approval and decline while a claim is active and clears
  the claim in its transaction. A failed mint or audit write releases it (best effort, logged).
  The loser gets `409 decision_in_progress`. No contract change; `mintClaim` is not returned by
  the API. Commit 072c7a9.

| TC | Steps | Expected | Actual |
|---|---|---|---|
| TC-321-09 | Two approvals in parallel threads, mint takes 0.2 s (`test_mint_claim.py`) | Exactly 1 `mint_loan` call; one 200, one 409 `decision_in_progress` | Pass (also a double click by one underwriter) |
| TC-321-10 | Decline / conditional approval while the approval is minting | 409 `decision_in_progress`; approval wins with token 1 | Pass (2 tests) |
| TC-321-11 | Approve and decline in parallel, 5 rounds | At most one mint; final status matches it (approved + token, or declined + no token) | Pass |
| TC-321-12 | Claim 6 min old / 4 min old already stored | Taken over (200, 1 mint) / 409 and nothing minted | Pass (2 tests) |
| TC-321-13 | Mint fails, then Approve again; audit write fails; release itself fails | Claim released, second Approve 200 (KI-31 unchanged); release failure logged, still 502 | Pass (3 tests) |
| TC-321-14 | `claim_for_mint` on the Firestore emulator: two threads claim at once, decline during claim, release, stale takeover, decision clears | One claim wins; decline raises; only the owner's release clears; record_decision clears | Pass |
| TC-321-15 | Docker (10 Dec): two simultaneous `curl` approvals for AL-2026-0117 | One 200 (token 4), one 409 `decision_in_progress`; token 5 does not exist; no CRITICAL log | Pass |

### US-501 Green Mortgage Smart Incentive (Core)

- **Wire frame:** M-04 and W-03 (display is US-502, Mobile and Web leads).
- **Design (contract notes):** `mint(to, principalCents, baseAprBps, termYears, borrowerRef,
  berIndex)` (new signature, approved because `chain.py` is the only caller). `berIndex` is the
  position in A1 … G (0–14, B3 = 5). Public constants `GREEN_DISCOUNT_BPS = 25`,
  `GREEN_MAX_BER_INDEX = 5`. The Loan struct keeps `aprBps` as the final rate and adds `baseAprBps`
  and `berIndex`. `LoanMinted` is unchanged (its `aprBps` = final); new event
  `GreenDiscountApplied(tokenId, baseAprBps, aprBps)`. Reverts `InvalidLoanTerms` for
  `berIndex > 14` or a rate that would reach 0.
- **Design (backend):** `backend/app/green.py` `green_incentive(ber, base_apr_bps)`, BER order taken
  from `models.Ber`. `applications/{id}.greenIncentive` set at submission; `loanNote` gains `aprBps`
  (from the event), `baseAprBps`, `greenDiscountBps`. Metrics are not recomputed; the audit record is
  unchanged.
- **Implementation notes:** `test_green.py` reads `LoanNote.sol` and fails if the Solidity and
  Python constants differ. One existing test was updated (not deleted): its sample property is BER
  B2, which now qualifies, so the expected rate changed from 390 to 365. ABI changed → redeploy.

| TC | Steps | Expected | Actual |
|---|---|---|---|
| TC-501-01 | Contract: mint A1 and B3 at base 390 | aprBps 365, baseAprBps 390, `GreenDiscountApplied` emitted | Pass |
| TC-501-02 | Contract: mint C1 and G | aprBps 390, no `GreenDiscountApplied` | Pass |
| TC-501-03 | Contract: berIndex 15 | Revert `InvalidLoanTerms` | Pass |
| TC-501-04 | Contract: base 25 or 10 with A1; base 26 with A1 | Revert / revert / aprBps 1 | Pass |
| TC-501-05 | Contract: mint from a non-minter | Revert `AccessControlUnauthorizedAccount` | Pass |
| TC-501-06 | Existing contract tests on the new signature | All pass | Pass (19 earlier tests) |
| TC-501-07 | Python and Solidity constants equal (`test_python_rule_matches_the_contract_constants`) | Equal | Pass |
| TC-501-08 | `green_incentive` for all 15 BERs | A1–B3 → 365, C1–G → 390 | Pass |
| TC-501-09 | API: submit + approve for A1, B3, C1, G | Preview `aprBps` = `loanNote.aprBps`; metrics unchanged | Pass |
| TC-501-10 | Audit record keys after the change | Only the 5 original keys; audit check `matches: true` | Pass |
| TC-501-11 | Real contract via `Web3Chain`: B3, G, berIndex 15 | 365 / 390 / ChainError | Pass |
| TC-501-12 | Docker: `getLoan(3)` for the seeded B3 application | aprBps 365, baseAprBps 390, berIndex 5 | Pass (step 10) |

### US-323 On-chain loan-note status follows the application (Core)

- **Wire frame:** M-04 (shows `loanNote.chainStatus`). Web buttons for funded/closed are optional.
- **Design (contract notes):** `setStatus(tokenId, to)`, `MINTER_ROLE` only, forward only:
  `uint8(to) == uint8(from) + 1`, else revert `InvalidStatusChange(tokenId, from, to)`. Emits
  `LoanStatusChanged(tokenId, from, to)`.
- **Design (sequence):** `POST /applications/{id}/status {to: funded|closed}` →
  `check_transition` → require `loanNote.tokenId` (else 409 `no_loan_note`) →
  `chain.set_loan_status` (else 502 `chain_failed`) → `repository.record_chain_status`: one
  transaction with status, history, `loanNote.chainStatus`, `loanNote.chainStatusTxHash` (dotted-path
  update, other `loanNote` fields kept). Same "chain first, then one transaction" pattern and
  CRITICAL log as approval (`decisions.py`).
- **Implementation notes:** new module `backend/app/loan_status.py`; `ChainClient` gained
  `set_loan_status` and `get_loan_status`. `chainStatus` values stay `minted/funded/closed` (no
  rename). No existing test had to change: every test that reaches `funded` already approved
  through the mint path.

| TC | Steps | Expected | Actual |
|---|---|---|---|
| TC-323-01 | Contract: Minted → Funded → Closed | Works, `LoanStatusChanged` each time | Pass |
| TC-323-02 | Contract: Minted → Closed | Revert `InvalidStatusChange` | Pass |
| TC-323-03 | Contract: backwards and repeated moves | Revert | Pass |
| TC-323-04 | Contract: stranger, token owner, admin | Revert (not minter) | Pass |
| TC-323-05 | Contract: unknown token | Revert `ERC721NonexistentToken` | Pass |
| TC-323-06 | API: funded then closed (`test_funded_then_closed_updates_chain_and_chain_status`) | Chain and `chainStatus` follow; other loanNote fields kept | Pass; also Docker steps 6–7 |
| TC-323-07 | API: chain fails on funded / closed | 502 `chain_failed`; status, chainStatus, history unchanged | Pass (2 cases) |
| TC-323-08 | API: approved without loan note | 409 `no_loan_note`, chain untouched | Pass |
| TC-323-09 | API: skip / borrower / repeat | 409 / 403 / 409, chain never moved | Pass |
| TC-323-10 | API: Firestore fails after the chain call | Logged CRITICAL with tokenId and tx hash | Pass |
| TC-323-11 | Firestore emulator: `record_chain_status` | Only chain fields change; refused repeat writes nothing | Pass |
| TC-323-12 | Real contract via `Web3Chain` | Skip reverts, funded/closed work, repeat reverts | Pass |

### US-604 Synthetic demo data (Core)

- **Wire frame:** W-02 (the 7 applications, one per status), M-05 (message thread).
- **Design:** `scripts/seed_emulator.py` keeps the 10 users, the 7 W-02 references, the guard and
  the wipe. Each application is built with `new_application_doc`, `integrations.compute_metrics`,
  `green_incentive`, a stub committee result stored by `record_deliberation`, and decisions via
  `apply_decision` / `record_decision`. `--chain` checks the chain and the salt first, then mints
  through `apply_decision` and moves funded/closed through `apply_loan_status`.
- **Implementation notes:** `"seed-illustrative"` metrics are gone. No made-up hashes are written.
  Running it with `--chain` exposed a `MismatchedABI` warning on every mint (the receipt also
  carries Transfer / `GreenDiscountApplied` logs); `Web3Chain` now discards unrelated logs.

| TC | Steps | Expected | Actual |
|---|---|---|---|
| TC-604-01 | Seed without `--chain`, read back | 7 apps; calc metrics with `checks`; `greenIncentive`; 6 stub deliberations (4 steps); 5 decisions; loanNote null; warning printed | Pass |
| TC-604-02 | Seed with `--chain` (Hardhat node, 29 Nov) | Tokens 1–3 for -0115 / -0108 / -0099; audit check `matches: true`; chainStatus = onChainStatus | Pass |
| TC-604-03 | Seed with `--chain` in Docker | As TC-604-02 | Pass (Docker step 2) |
| TC-604-04 | Real-chain tests with `-W error::UserWarning` | No `MismatchedABI` warning | Pass |
| TC-604-05 | `seed_emulator.py --check-only` with model gbr-1 and the old seed values (10 Dec) | Story check fails on -0117 (live demo, LTV 96.0 %) and -0099 (closed, LTV 93.2 %); exit 1; nothing written | Pass |
| TC-604-06 | Same, after -0117 loan/deposit 300,000/95,000 and -0099 240,000/85,000 | All 7 "ok" (-0117 and -0099 LTV 86.0 %; declined -0104 fails LTV, named in its reason); exit 0 | Pass |
| TC-604-07 | Seed without `--chain` (separate emulator), read back | 7 `valuations/` docs; each application's valuation = its saved doc (estimate, low, high, modelVersion gbr-1), `requestedBy` = the borrower; no "seed" model version | Pass |
| TC-604-08 | Model missing (estimate_value returns `stub-0`) (`test_refuses_the_stub_model`) | Seed exits before writing | Pass |
| TC-604-09 | Story-check rules (`test_seed_story_check.py`) | approved/funded/closed and -0117 must pass; declined must fail a check named in its reason; loan + deposit = asking | Pass (10 tests) |
| TC-604-10 | `seed_emulator.py --check-only` after Taras retrained the model on Daft.ie listings (`gbr-2`, PR #60), old seed values (14 Dec) | Story check fails on -0115 (approved; estimate 263,000, loan 240,000, LTV 91.2 %); exit 1; nothing written | Pass |
| TC-604-11 | Same, after -0115 loan/deposit 230,000/90,000 (Taras's proposal; loan + deposit = asking 320,000) | All 7 "ok" (-0115 LTV 87.5 %, LTI 2.95); exit 0 | Pass (PR #62) |
| TC-604-12 | Docker rebuilt (API serves `gbr-2`), seed with `--chain`, audit check on -0115 / -0108 / -0099 (14 Dec) | Tokens 1–3; `matches: true` and chainStatus = onChainStatus for all three; tamper -0115 `metrics.ltv` 0.8745 → 0.5 gives `matches: false`, restore gives `true` | Pass |

### US-241 Portfolio stress test (Core backend for W-06)

- **Wire frame:** W-06 (stress-testing page, Web). Core provides the endpoint only.
- **Design:** `POST /stress-test`, underwriter only (`require_role(underwriter)`, same token check as
  every other endpoint). New module `backend/app/stress_test.py`: loads every application with
  the new read-only `Repository.list_applications()`, skips `declined` and `closed`, and for
  each one calls `integrations.shocked_metrics(application, shock)`, which is the calculation
  module's `MortgageCalculator.compute_metrics(Application.from_dict(app), rate_shock_bps=shock)`
  for shocks 0, 100, 200, 300. DTI limit = the module's `max_dti` (`integrations.max_dti()`).
  Response `{dtiLimit, checkedAt, applicationCount, scenarios[], applications[]}` (see
  `docs/api.md`).
- **Implementation notes:** no rate or DTI maths in the backend. `breach` uses the module's own
  `checks.dtiOk`. The only arithmetic in Core is counting breaches and averaging the module's
  figures for the summary rows. Recomputed from `financials`; the stored `metrics` are ignored
  (tested). Zero income: `dti: null`, never a breach, counted in `dtiUnavailable`, skipped by
  `averageDti`. Writes nothing to Firestore or the chain; no LLM.

| TC | Steps | Expected | Actual |
|---|---|---|---|
| TC-241-01 | No token / 11 malformed tokens | 401 `unauthenticated` | Pass (added to the auth matrix, 12 cases) + `test_no_token_is_401` |
| TC-241-02 | Borrower, broker | 403 `forbidden` | Pass (2 cases) |
| TC-241-03 | Portfolio with 4 open + 1 declined + 1 closed | 4 listed, declined and closed left out, shape exact, 4 scenarios in order | Pass |
| TC-241-04 | Compare every result with `MortgageCalculator.compute_metrics(..., rate_shock_bps)` | `monthlyRepayment`, `dti`, `breach` equal | Pass |
| TC-241-05 | Overwrite stored `metrics` with nonsense | Results still from `financials` | Pass |
| TC-241-06 | Scenario rows vs application rows | `breaches`, `dtiUnavailable`, averages agree | Pass |
| TC-241-07 | Repayment and DTI as shock rises | Never go down (per application and averages); breaches never go down | Pass |
| TC-241-08 | Tight application (income 62k, debts 400) | No breach at 0 bps, breach from +100 (DTI 0.387 → 0.4255) | Pass |
| TC-241-09 | Income 0 | `dti: null`, `breach: false`, `dtiUnavailable: 1` in every scenario | Pass |
| TC-241-10 | Repository (applications, decisions, deliberations) before vs after | Unchanged | Pass |
| TC-241-11 | Empty portfolio | `applicationCount: 0`, averages `null` | Pass |
| TC-241-12 | Firestore emulator: create 3 apps, read back, stress them | Calc-module figures; declined left out; every stored application unchanged | Pass (separate emulator on port 8095, 29 Nov) |
| TC-241-13 | By hand, read-only, against the seeded emulator (7 W-02 applications, after the Docker run) | 4 open (-0108, -0112, -0117, -0121); 0 breaches at every shock; average DTI 0.2334 → 0.3124; nothing changed | Pass |

Commands: `cd backend && .venv/bin/python -m pytest -q tests/test_stress_test.py` → 13 passed,
1 skipped (emulator test). Emulator: 19 passed (`test_stress_test.py` + `test_firestore_repository.py`).
Whole backend: 396 passed, 12 skipped.

### US-151 Fast-track appraisal fee, Stripe test mode (Core backend for M-06)

**What was built** (`backend/app/payments.py`, endpoints in `main.py`):

- `POST /applications/{id}/payments` (borrower, own application only, same 404 rule as
  `GET /applications/{id}`): creates a Stripe PaymentIntent for 9500 EUR cents (€95.00) with
  automatic payment methods and metadata `applicationId` + `borrowerId`. Returns `paymentId`,
  `clientSecret`, `publishableKey`, `amount`, `currency`. **Writes nothing.**
- `POST /applications/{id}/payments/{paymentId}/confirm`: the backend **retrieves the intent from
  Stripe** and only if `status == "succeeded"`, amount/currency are 9500/`eur` and
  `metadata.applicationId` is this application, it writes `payments/{paymentId}` and
  `applications/{id}.payment = {status: "paid", paymentId}` in **one transaction**
  (`FirestoreRepository.record_payment`, `@firestore.transactional`, `tx.create` for the payment).
- Errors: `409 already_paid`, `409 payment_not_allowed` (declined/closed), `409
  payment_not_confirmed`, `502 payment_provider_unavailable`, `503 payments_not_configured`. In every
  error case nothing is written.
- Repeating a confirm returns the stored record and writes nothing. A **second** succeeded intent
  on an already-paid application gets `409 already_paid` and a WARNING log with both PaymentIntent
  IDs for a manual refund (no automatic refund).
- Paying changes neither the application status nor the audit record. `ApplicationOut` now also
  returns the existing `payment` field. Firestore rules unchanged (clients only read `payments`).

**Keys and safety:** keys only from `STRIPE_SECRET_KEY` / `STRIPE_PUBLISHABLE_KEY` (Stripe's own
names; the secret is a `SecretStr`). Unless they start with `sk_test_` / `pk_test_` the endpoints
answer 503 and never call Stripe; the rest of the API still starts. Error messages give only the
Stripe exception class, never the key. `AL_PAYMENT_MODE=fake` gives an in-memory provider; **no
test calls Stripe**. Both keys are in `.env.example` (empty) and passed to the API in
`docker-compose.yml`. `stripe==17.1.0` is pinned in `backend/requirements.txt`.

**Tests** (`tests/test_payments.py`, 33 tests, plus 2 rows in the `test_auth.py` PROTECTED matrix
and 1 emulator test in `test_firestore_repository.py`):

| Acceptance point | Test(s) |
|---|---|
| Start returns the 5 fields, intent has 9500/eur + metadata, nothing written | `test_start_creates_intent_and_writes_nothing` |
| Only the owning borrower (broker/underwriter 403, other borrower 404, unknown id 404, no token 401) | `test_only_the_owner_borrower_may_pay` ×3, `test_unknown_application_is_404`, `test_auth.py` |
| Already paid → 409 `already_paid` | `test_already_paid_is_409` |
| Declined / closed → 409 `payment_not_allowed`, no intent created | `test_declined_and_closed_cannot_pay` ×2 |
| Success writes payment + application together; status unchanged | `test_confirm_success_writes_payment_and_application_together`, emulator test |
| Every non-success status writes nothing | `test_every_non_success_status_writes_nothing` ×6 |
| Payment for another application; wrong amount/currency; unknown ID | `test_payment_for_another_application_is_rejected`, `test_wrong_amount_or_currency_is_rejected` ×2, `test_unknown_payment_id_is_rejected` |
| Stripe down → 502, nothing written | `test_provider_down_on_start_is_502`, `test_provider_down_on_confirm_is_502_and_writes_nothing` |
| Repeated confirm is idempotent | `test_repeated_confirm_is_idempotent`, emulator test |
| Second succeeded intent → 409 + log with both IDs | `test_second_successful_payment_is_409_and_logged`, emulator test |
| Audit check unaffected | `test_audit_record_and_audit_check_unaffected_by_payment` |
| `sk_test_` / `pk_test_` guard; live key → 503 and not echoed; keys from Stripe env names | `test_stripe_provider_refuses_non_test_keys` ×6, `test_live_key_through_the_api_is_503_and_key_not_echoed`, `test_keys_come_from_stripes_env_names` |

**Results (29 Nov 2026, branch `core/us-151-stripe-payments`):** backend without emulator
**453 passed, 12 skipped**; with the Firestore + Auth emulators (separate test ports, the Docker
stack was running) **461 passed, 5 skipped**; ruff clean; `docker compose config` valid.

**Live check against Stripe test mode (29 Nov 2026, Docker stack, seeded AL-2026-0121):** the first
run found a bug the fake provider could not show: confirm crashed with 500 because stripe-python 17
objects are not dicts (`dict(pi.metadata)` → `TypeError`). Fixed on `core/us-151-metadata-fix`
(`pi.metadata.to_dict()`), with 3 offline tests on real `stripe.PaymentIntent` objects (they fail on
the old code). Re-run after the fix:

| Step | Expected | Actual |
|---|---|---|
| Start payment (borrower token from the Auth emulator) | 201, 9500 / eur | 201, `paymentId` `pi_3UhFb9…`, `clientSecret` and `publishableKey` (`pk_test_`) present |
| Confirm before paying | 409 `payment_not_confirmed`, nothing written | 409 (`requires_payment_method`); `payment` null, `payments/` empty |
| Pay with `pm_card_visa` (inside the api container) | `succeeded` | `succeeded`, 9500 eur, `livemode: false` |
| Confirm | 200, both documents written | 200; `payments/{id}` with all 7 fields; `application.payment = {status: "paid", paymentId}`; status still `applied` |
| Confirm again | same result, nothing new | 200, same body; `updatedAt` and the payment document unchanged |
| Start a second payment | 409 `already_paid` | 409 `already_paid` |

Backend tests after the fix: **458 passed, 13 skipped**; ruff clean. **Not done:** the PaymentSheet
screen in the Android app (M-06) was not tested here.

### US-602 / US-603 / US-341 housekeeping (Core)

- CI (`.github/workflows/ci.yml`): new `contracts` job (Node 22, `npm ci`, `npm test`) and `mobile`
  job (JDK 21, `bash ./gradlew testDebugUnitTest`; `bash` because `gradlew` is committed without the
  executable bit, so no mobile file was changed). README "Tests" lists the new commands.
- `.gitignore`: Firebase/service-account keys, `*.pem`, `*.key`, keystores, `__pycache__/`,
  `*.py[cod]`, `!.env.example`. 18 tracked `.pyc` files removed from the index.
- Docker: a one-shot `deploy` service (`contracts/Dockerfile`) waits for a healthy anvil, deploys
  LoanNote and exits; the API starts only after it succeeds.

## e) Depends on teammate

| What | Owner | Status |
|---|---|---|
| Show `greenIncentive` and `loanNote.aprBps` (US-502, M-04 / W-03) | Mobile + Web leads | Backend ready; message with the field names drafted |
| Audit hash check screen (W-05) and audit pack (US-253) | Web lead | Endpoint ready; message drafted |
| Optional "Mark funded" / "Close loan" buttons | Web lead | Otherwise demoed from `/docs` |
| Fee screen M-06: PaymentSheet + confirm call (US-151) | Mobile lead (Eoin) | Endpoints ready; message in the Step 6b report |
| Stripe test-mode account and keys for the demo machine (US-151) | Artur | Done (29 Nov); keys only in the git-ignored root `.env` |
| Final step of the end-to-end test (US-605) | Taras | `audit-check` on seeded -0115 / -0108 / -0099 returns `matches: true` |

## f) Known issues (input for US-607)

1. **Base APR mismatch (decision D6, open):** the calculation module uses 4.00 % for metrics and
   repayments; the loan note default is 3.90 % (`AL_DEFAULT_APR_BPS`). Neither was changed.
2. **Chain succeeds, then the Firestore write fails** (approval or funded/closed): the chain is ahead
   of Firestore. Logged at CRITICAL with application ID, tokenId and tx hashes; not repaired
   automatically. Tested for both paths.
3. **Token without an audit hash** (mint succeeded, `recordAudit` failed): logged as orphaned. The
   audit check then reports `matches: false` (on-chain hash is all zeros); there is no separate code.
4. **ABI changed** (new `mint` signature, `setStatus`): anyone with an old
   `contracts/deployments/local.json` gets `mint_failed` until they redeploy
   (`docker compose up --build` or `npm run deploy:local`).
5. **Applications created before US-501** have `greenIncentive: null` (only the seed fills it).
6. **Seed:** step timestamps inside the stub deliberation use the real time, not the back-dated seed
   time. `riskTier` is still set by hand (open decision in `docs/data-model.md` §5). The stub
   committee recommends `decline` for AL-2026-0112, which the underwriter conditionally approved.
7. **The committee in the seed and tests is the stub** (`isStub: true`).
8. **No automatic `funded`:** the state machine allows `system` to fund, but nothing triggers it.
   Paying the fee (US-151) deliberately does not change the status.
9. **Fee paid but never confirmed (US-151):** there is no Stripe webhook, so if the app closes
   after PaymentSheet succeeds and before confirm, Stripe has the money but Firestore does not.
   Confirm is safe to repeat, so the app should retry it on next open; otherwise it shows up only
   in the Stripe dashboard.
10. **Second payment (US-151):** two intents started in parallel and both paid gives one recorded
    payment, a 409 for the other and a WARNING log; the refund is manual in the Stripe dashboard.
11. **US-151 PaymentSheet (M-06) not tested by Core**; the backend was tested live against Stripe
    test mode (see US-151 section).

## g) Core input for the retrospective (for Artur to edit)

- Went well: every Core story was finished in small steps, each with tests and a report before the
  next one started.
- Went well: Docker was verified end to end this sprint (it could not run in Sprint 2).
- Went well: putting the green rule in the contract, with a test that keeps Python and Solidity in
  step, avoided two sources of truth.
- Went well: seeding through the backend code found a real issue (the `MismatchedABI` warning) that
  the unit tests did not show.
- To improve: several branches were stacked because PRs were not merged in between; merge each PR
  before starting the next story.
- To improve: two mistakes with the working folder and branch (commands run in the wrong
  repository, and Core work started on a teammate's branch) cost time; check
  `git branch --show-current` and the folder first.
- To improve: decide the base APR (4.00 % vs 3.90 %) as a team.
- Action: one PR from develop for Sprint 3 Core, reviewed by Taras and Ronel; redeploy the contract
  after merging.
