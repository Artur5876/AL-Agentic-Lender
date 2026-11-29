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

- **D1. The audit record is frozen.** Don't change `build_audit_record`, `canonical_json` or `audit_hash`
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
