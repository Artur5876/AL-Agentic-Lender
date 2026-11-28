# Sprint 3 — Core plan (Artur, Core lead)

Group 11, AL: Agentic Lender. Jira project: AL. Sprint 3 deadline: _[FILL IN]_. Final demo: Mon 4 Jan 2027.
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

| # | Step | Stories | Status |
|---|---|---|---|
| 0 | Recon + this plan | — | Done (awaiting review) |
| 1 | Housekeeping Musts (one commit per story) | US-603, US-341, US-602 | To do |
| 2 | Broker assignment + rules/tests for messages, support requests, reviews, payments | US-304 | To do |
| 3 | Audit verify endpoint | US-332 | To do |
| 4 | Green Mortgage Smart Incentive | US-501 | To do |
| 5 | On-chain loan-note status follows the application | US-323 | To do |
| 6 | Synthetic demo data | US-604 | To do |
| 7 | Optional, only on "do 7a" / "do 7b": Stripe test-mode payments (US-151) / rate-shock endpoint (US-241) | — | Not started |
| 8 | Core regression check from a clean state | all | To do |
| 9 | Sprint documentation drafts (docs/sprint3/core/) | own stories | To do |

## Decisions (filled in as Artur answers)

- Green incentive BER threshold: **B3 or better** (A1–B3 qualify, C1 and worse do not). Agreed 2026-11-28.
- On-chain status field for US-323: **keep `loanNote.chainStatus`** (`minted` → `funded` → `closed`);
  the web already reads it. No new `onchainStatus` field.
- Reviews: **all staff (brokers and underwriters) can read**, borrowers read their own.
