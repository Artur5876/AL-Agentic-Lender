# Sprint 3 — Core plan (Artur, Core lead)

Group 11, AL: Agentic Lender. Jira project: AL. Sprint 3 deadline: Sun 29 Nov 2026 (night). Final demo: Mon 4 Jan 2027.
Re-read this file at the start of every step.

## Hard rules

1. Git: read-only commands only (status, diff, log, show, branch --list). Never run add, commit, push,
   checkout, switch, merge, rebase, reset, restore, stash or tag. Artur does all of that.
2. One step per turn. Finish the step, run the tests, print the Step Report, then STOP and wait for "next".
3. Stay in Core code (backend, contracts, firestore.rules, data-model docs, docker compose, scripts, CI).
   Do not edit mobile, web or AI agent code. If something is needed there, put it under "Messages for teammates".
4. Don't change an existing interface someone else uses (endpoint request/response, Firestore field name,
   contract function signature) without asking Artur first.
5. LLMs never do arithmetic. LTI, LTV, DTI and repayments come only from the calculation module (US-410).
   Don't change the agents.
6. Synthetic data only. No real keys or secrets anywhere; read them from environment variables and update
   .env.example. Stripe test mode only. Don't open or print real .env files.
7. Run the tests yourself and paste the real command and result. Never write "should pass". If something
   can't be run (Docker, emulators), say so and give the exact command.
8. Small diffs in the existing code style. No new dependency unless needed; if one is added, say why.
9. If a requirement is unclear or conflicts with the backlog, stop and ask. Don't invent business rules.

## Step Report (end of every step)

1. Story + Jira key, and what changed (max 5 lines, plain English).
2. Files changed.
3. Tests run: command -> result (pass/fail counts).
4. How Artur checks it by hand: max 5 numbered steps.
5. Git commands for Artur (explicit file paths, never `git add .`): `git switch -c <branch>`
   (repo convention: `core/us-xxx-short-name`), `git add <files>`,
   `git commit -m "<type>(core): US-xxx <summary>" -m "<why>. Refs AL-xx"`, `git push -u origin <branch>`;
   PR title + 3-line description + suggested reviewer; what to do before the next step.
6. Jira: which issue to move and to which status.
7. Messages for teammates: short, friendly WhatsApp message (1-3 lines) + exact field/endpoint names.
8. Interview prep: 3 examiner questions, each with a 2-line answer.
9. Open questions for Artur.

## Jira keys

| Story | Jira | Jira status at Step 0 |
|---|---|---|
| US-304 Assign each application to a broker | AL-31 | In Progress |
| US-323 On-chain loan-note status | AL-37 | In Progress |
| US-332 Check a stored decision against the chain | AL-39 | In Progress |
| US-341 One-command start | AL-40 | To Do |
| US-501 Green Mortgage Smart Incentive | AL-52 | In Progress |
| US-502 Show green incentive (Eoin/Ronel) | AL-53 | To Do |
| US-601 Shared GitHub repository | AL-54 | To Do |
| US-602 Automatic tests on GitHub | AL-55 | To Do |
| US-603 Keep keys out of GitHub | AL-56 | To Do |
| US-604 Synthetic demo data | AL-57 | In Progress |

## Steps

Before Step 1 (done 28 Nov): US-304 broker assignment (AL-31) is **Done** on branch
`core/us-304-broker-assignment`, merged into develop (d13e900). Backend 319 passed, 7 skipped.

| # | Step | Stories (Jira) | Status |
|---|---|---|---|
| 0 | Refresh this plan (no code) | — | Done |
| 1 | Housekeeping gaps: `__pycache__`/`*.pyc` in .gitignore + untrack .pyc; CI contracts job (+ mobile unit tests if no mobile change); README test commands | US-602 (AL-55), US-603 (AL-56) | Done (`c7f02de`, `7bbd2e0`, `000f563`) |
| 2 | Audit check `GET /applications/{appId}/audit-check` (D2) | US-332 (AL-39) | Done (`4088d27`) |
| 3 | Green Mortgage Smart Incentive: contract discount + backend + greenIncentive (D3) | US-501 (AL-52) | Done (`99d2ae4`) |
| 4 | On-chain status follows the application: `setStatus` + POST status path (D4) | US-323 (AL-37) | Done (`3823eb0`) |
| 5 | Synthetic demo data, consistent, real chain data with `--chain` (D5) | US-604 (AL-57) | Done (`36c58c6`) |
| 6 | Optional, only on "do 6a" / "do 6b": 6a stress-test endpoint (US-241), 6b Stripe test-mode payments (US-151) | US-241, US-151 | Skipped (not requested) |
| 7 | Clean-state regression (all suites; Docker end-to-end if possible) | all | Done (29 Nov: all suites green, Docker end-to-end verified) |
| 8 | Sprint 3 Core documentation drafts in `docs/sprint3/core-sprint3.md` | own stories | Done (`b184c66`, draft; Artur edits section g) |

## Decisions (filled in as Artur answers)

- **D1. The audit record is frozen.** *(Replaced by D7 on 10 Dec 2026, see "Final fixes" below.)* Don't change `build_audit_record`, `canonical_json` or `audit_hash`
  (would break every hash already on-chain). New fields (green incentive, chain status) stay out of it.
- **D2. US-332** `GET /applications/{appId}/audit-check`. Underwriters and the assigned broker (borrowers
  403; other brokers 404, as GET /applications/{id}). Rebuild with the existing
  `build_audit_record(application, application["decision"], deliberation creditMemo)`, hash it, read
  `getAuditHash(tokenId)`, return `{applicationId, tokenId, recomputedHash, storedHash (loanNote.auditHash),
  onChainHash, matches (recomputed == on-chain), checkedAt}`. Writes nothing. Errors: 409 `not_minted`
  (no loanNote), 502 `chain_unavailable`.
- **D3. US-501** BER A1–B3 qualifies; 25 bps off the base APR (`AL_DEFAULT_APR_BPS`, 390). The contract
  applies it. New signature (approved; chain.py is the only caller):
  `mint(address to, uint256 principalCents, uint16 baseAprBps, uint8 termYears, bytes32 borrowerRef, uint8 berIndex)`.
  `berIndex` = position in A1 A2 A3 B1 B2 B3 C1 C2 C3 D1 D2 E1 E2 F G (0–14, B3 = 5). Constants
  `GREEN_DISCOUNT_BPS = 25`, `GREEN_MAX_BER_INDEX = 5`. Loan struct keeps `aprBps` (final rate), adds
  `baseAprBps` and `berIndex`. Revert `InvalidLoanTerms` if berIndex > 14 or APR would be <= 0.
  `LoanMinted` unchanged (aprBps = final); new event `GreenDiscountApplied(tokenId, baseAprBps, aprBps)`.
  Backend: `green_incentive(ber, base_apr_bps)` in `backend/app/green.py` (order from `models.Ber`) + a
  pytest that fails if LoanNote.sol's constants differ from Python's. Firestore:
  `applications/{id}.greenIncentive = {qualifies, ber, discountBps, baseAprBps, aprBps}` set at submission
  (US-502 preview); `loanNote` gains `aprBps` (final, from LoanMinted), `baseAprBps`, `greenDiscountBps`.
  LTI/LTV/DTI/repayment metrics are NOT recomputed with the discount.
- **D4. US-323** contract `setStatus(uint256 tokenId, LoanStatus to)`, MINTER_ROLE only, forward only
  Minted→Funded→Closed (else revert `InvalidStatusChange`), event `LoanStatusChanged(tokenId, from, to)`.
  Backend POST /applications/{id}/status with `to` = funded/closed: `check_transition` → require
  `loanNote.tokenId` (else 409 `no_loan_note`) → `chain.set_loan_status` → one Firestore transaction
  (status + history + `loanNote.chainStatus` + `loanNote.chainStatusTxHash`). Chain failure → 502
  `chain_failed`, status unchanged. Same "chain first, then one transaction" pattern and critical log as
  decisions.py. chainStatus values stay minted/funded/closed.
- **D5. US-604** keep the 10 users and 7 W-02 applications (same refs, one per state). Metrics from
  `integrations.compute_metrics` (drop "seed-illustrative"); `greenIncentive`; every application past
  `applied` gets a stub deliberation + aiRecommendation shaped like `record_deliberation` (`isStub: true`);
  a decision for decided ones. New `--chain` flag (anvil + deployed contract): approved/funded/closed go
  through `apply_decision` then the US-323 path, so loan notes and audit hashes are real and audit-check
  returns `matches: true`. Without `--chain`: `loanNote: null` and a printed warning. Never write made-up
  hashes. Keep the emulator-only guard and the wipe.
- **D6. Base APR mismatch:** calc module base_apr 4.00 % vs loan note default 3.90 %. Change neither;
  list under "Open questions" in Step 3.

- Green incentive BER threshold: **B3 or better** (A1–B3 qualify, C1 and worse do not). Agreed 2026-11-28.
- On-chain status field for US-323: **keep `loanNote.chainStatus`** (`minted` → `funded` → `closed`);
  the web already reads it. No new `onchainStatus` field.
- Reviews: **all staff (brokers and underwriters) can read**, borrowers read their own.

## Final fixes (supervisor feedback 8 Dec)

Supervisor feedback from Kapal on 8 Dec 2026, Core items F3, F4 and F5, plus a review of Eoin's merged PR #53.
Started 10 Dec 2026 on develop @ acb2775.

**Dates:** today Thu 10 Dec 2026 · everything merged to develop by **Mon 14 Dec** · preview tag for the supervisor
**Tue 15 Dec** · code freeze **Fri 18 Dec 2026, 17:00** · presentation **Mon 4 Jan 2027**.

**Git (stricter than hard rule 1):** Artur alone commits, pushes, merges and tags. Claude runs only read-only git
(`status`, `diff`, `log`, `show`, `branch --list`, `branch --show-current`), never `git -C`, never `gh`. Before each
step Artur confirms a `core/<short-name>` branch created from an up-to-date develop. No edits on develop or main.

### Feedback

- **F3 (US-332, AL-39).** The audit check misses changes made after approval to the loan amount, income, asking
  price or borrower. `build_audit_record` hashes only applicationId, decision, creditMemo, valuation and metrics.
- **F4 (US-604, AL-57).** The seed hard-codes Aoife's valuation (AL-2026-0117: 380000, modelVersion "seed"), but
  the model gives 349000. The other six seed applications have no valuation.
- **F5 (KI-12; US-251 / US-321).** Two approvals at the same moment can both mint, and the loser's token is
  orphaned (KI-10).

### Decisions

- **D7 (replaces D1). Audit record v2.** Record = current fields + `auditVersion: 2` + `borrowerId`,
  `borrowerName`, `buyerType`, the whole `financials` map (grossAnnualIncome, monthlyDebts, deposit, loanAmount,
  termYears) and the whole `property` map (county, floorAreaM2, bedrooms, propertyType, ber, askingPrice).
  Excluded (these legitimately change after approval): status, statusHistory, loanNote, payment, brokerId, riskTier,
  aiRecommendation, greenIncentive, updatedAt. `canonical_json` and `audit_hash` stay unchanged. No v1
  compatibility: old loan notes give `matches: false` until re-seeded (recorded in known-issues and the README
  seed section). If anything outside backend/ rebuilds the record, stop and tell Artur.
- **D8. KI-12: claim before minting.** `claim_for_mint(app_id, uid, now)` in one transaction (Firestore) or one
  lock (in-memory) re-reads the application, re-checks that approval is allowed, and fails if a `mintClaim`
  younger than 5 minutes exists. Otherwise it sets `mintClaim: {by, at}`. `apply_decision` calls it before
  minting. `record_decision` clears it inside its existing transaction. MintFailed releases it (best effort,
  logged on failure). The loser gets 409 `decision_in_progress`, and so do conditional approval and decline while
  another request holds an active claim. No contract change. Document `mintClaim` in data-model.md and the 409 in
  api.md.
- **D9. Seed valuations come from the model.** Each seed application is valued like the API does it
  (`integrations.estimate_value`, saved like POST /valuations, linked like POST /applications). No valuation
  numbers in the seed. Refuse to seed with modelVersion `stub-0`. A story check runs before the wipe and exits
  non-zero, printing a table (ref, status, estimate, asking, loan, LTV, LTI, failed checks), if:
  underwriter_approved, funded or closed fails any calc check; the declined one passes them all, or its REASONS
  don't name the failing check; or Aoife (AL-2026-0117) fails any check. If it fails, propose new synthetic
  loan/deposit values (loan + deposit = asking, valuation untouched) and ask Artur first.
- **D10.** Don't change `ai/` (Taras), `mobile/` (Eoin) or `web/` (Ronel). `integrations.estimate_value` keeps its
  stub fallback (Open question).

### Steps (one per turn; tests + Step Report, then wait for "next")

| # | Step | Stories (Jira) | Status |
|---|---|---|---|
| 0 | Recon + this section (no code) | — | Done (10 Dec: backend 458 passed / 13 skipped, ai 182 passed, contracts 33 passing) |
| 1 | Review Eoin's PR #53 (715602e: KI-32 passwords, KI-33 server IP), read-only, Pass/Fail with file:line | KI-32, KI-33 | Done (a–d Pass; README `server.ip` step missing) |
| 2 | F3 audit record v2 (D7) + tests in test_audit_check.py | US-332 (AL-39) | Done (`4cf57b0`, PR #55) |
| 3 | F5 KI-12 claim before minting (D8) + concurrency tests | US-251 / US-321 | Done (`072c7a9`, PR #56) |
| 4 | F4 seed valuations from the model + story check (D9) | US-604 (AL-57) | Done (`cf54a6c`, PR #57; Aoife 300000/95000, Lucy 240000/85000, model gbr-1) |
| 5 | Regression (all suites, Docker if possible) + docs (api, data-model, known-issues, core-sprint3) + release suggestions | all | Done (10 Dec: all suites green, Docker end-to-end verified) |
| 6 | Follow Taras's `gbr-2` model (PR #60): seed -0115 loan/deposit 230,000/90,000; API test compares with `MODEL_VERSION` (Taras's #61, closed as superseded) | US-604 (AL-57) | Done (`316c8f7`, `67a0c89`, `4ca0a83`; PRs #62, #63; 14 Dec: backend 491 passed / 14 skipped, ai 192 passed, contracts 33 passing, story check 7/7, Docker `--chain` audit check `matches: true` ×3) |
| 7 | Docs: README mobile `server.ip` step (missing since step 1) and the `gbr-2` rebuild commands; record step 6 | — | This branch |

**Still to do before the freeze:** preview tag Tue 15 Dec; regression of the rules, mobile, web and `e2e --agents` suites on the final `develop`; final code zip from the tag; team decision on the base APR (KI-09).
