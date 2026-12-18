# End-to-end test of the main scenario (US-605)

`scripts/e2e_main_scenario.py` runs the main scenario against the **local Docker stack**,
over HTTP with real Firebase ID tokens, the way the apps do:

**borrower applies → AI committee decides → underwriter approves → loan note minted →
audit hash checked**

Unit tests check each part on its own (with a fake chain). This test proves the parts work
together: emulators, API, AI committee and the LoanNote contract on anvil.

It stops at the first failed step, writes a report to this folder
(`docs/e2e/YYYY-MM-DD-HHMM.md`, UTC) and exits with code 1 if anything failed.
It only talks to `localhost` and the `demo-` emulator project.

## Steps and test cases

| ID | Step | Pass when |
|---|---|---|
| TC-605-01 | Stack is up, demo users sign in | `GET /health` 200; `aoife@example.com` (borrower) and `rachel@example.com` (underwriter) get ID tokens from the Auth emulator |
| TC-605-02 | Borrower gets a valuation | `POST /valuations` 201 with `estimate` and `valuationId` |
| TC-605-03 | Borrower applies | `POST /applications` 201, status `applied`. The application is built from the estimate (price = estimate, 20% deposit, LTI ≈ 3.5), so every calculation check passes |
| TC-605-04 | AI committee decides | Status becomes `ai_deliberated` within the timeout; `aiRecommendation.decision` is approve / conditionally_approve / decline; `deliberations/{id}` has 4 steps. With `--agents`: `isStub` is false |
| TC-605-05 | Underwriter approves, loan note minted | `POST …/status {"to":"underwriter_approved"}` 200; `loanNote` has `tokenId`, `txHash`, `auditHash`, `auditTxHash`, `chainStatus: minted` |
| TC-605-06 | Audit hash matches the chain | `GET …/audit-check`: `matches: true`, recomputed = stored = on-chain hash |
| TC-605-07 | Changed record is caught | Change `metrics.ltv` in the emulator → `matches: false`; restore → `matches: true` |
| TC-605-08 | Second approval is refused | Approving again gives 409, no second loan note |

The AI may recommend `conditionally_approve` (for example when the market research agent says
`caution`). The test accepts any decision and records it: the underwriter has the last word.

## How to run

From the repo root, in **PowerShell** (Docker builds from WSL can fail on credentials).

1. Root `.env` (copy of `.env.example`) needs:
   - `AL_BORROWER_REF_SALT`: any long random string, otherwise the approval returns `mint_failed`;
   - for the AI committee: `AL_COMMITTEE_MODE=agents`, `AL_GROQ_API_KEY`, `AL_GEMINI_API_KEY`,
     `AL_SERPER_API_KEY`, and Ollama running on the host with `llama3.2:3b` (`ollama serve`).
2. Nothing else on port 8000 (another dev server there answers instead of the API).
3. Fresh stack and demo users:

   ```powershell
   docker compose down -v
   docker compose up --build -d
   $env:FIRESTORE_EMULATOR_HOST="localhost:8080"; $env:FIREBASE_AUTH_EMULATOR_HOST="localhost:9099"
   .venv\Scripts\python.exe scripts\seed_emulator.py
   ```

4. Run:

   ```powershell
   .venv\Scripts\python.exe scripts\e2e_main_scenario.py            # any committee (stub is fine)
   .venv\Scripts\python.exe scripts\e2e_main_scenario.py --agents   # fails if the stub ran
   ```

   The AI committee takes about 2–3 minutes on CPU (default timeout 300 s with `--agents`,
   30 s without; change it with `--timeout`). After changing `.env`, recreate the API:
   `docker compose up -d --force-recreate api`.

| Failure | Usual cause |
|---|---|
| Step 1: `GET /health` 404 with an HTML page | Another server holds port 8000 |
| Step 1: sign in 400 | Seed not run (or the Firebase container restarted, which empties the emulators) |
| Step 4: still `applied` | The committee failed in the background: `docker compose logs api --since 10m`, look for `LLMError` above the polling lines (missing key, Ollama not running, quota, provider timeout) |
| Step 4: "the stub committee ran" | `AL_COMMITTEE_MODE` is not `agents` in the running API |
| Step 5: 502 `mint_failed` | `AL_BORROWER_REF_SALT` missing, or the `deploy` service failed (`docker compose ps -a`) |

## Recording a run (before each sprint review)

1. Commit the code first, so the report's `Commit` line has no "(uncommitted changes)".
2. Run with `--agents` on a fresh stack, as above.
3. Commit the report it writes. Do not commit stub or failed runs from debugging.

A run can also be checked by hand: `GET /applications/{id}` and `…/audit-check` as the
underwriter, the committee steps in the Emulator UI (`http://localhost:4000`, Firestore →
`deliberations/{id}/steps`), and the contract directly:

```powershell
$addr = (Get-Content contracts/deployments/local.json | ConvertFrom-Json).address
docker compose exec -T anvil cast call $addr "getLoan(uint256)((uint256,uint16,uint8,uint8,bytes32,uint16,uint8))" 1 --rpc-url http://127.0.0.1:8545
docker compose exec -T anvil cast call $addr "getAuditHash(uint256)(bytes32)" 1 --rpc-url http://127.0.0.1:8545
```

`getAuditHash` must equal `loanNote.auditHash` (with a `0x` prefix).

## Found by this test

- Sprint 3: the API image did not contain `ai/research` (US-413), so the API crashed at start in
  Docker in every committee mode. Fixed in `backend/Dockerfile`.
- Sprint 3: the market research extraction call to Gemini (it reads ~15 search snippets)
  sometimes took over 30 s. After two timeouts the whole committee failed and the application
  stayed `applied`. Timeout raised to 60 s for that agent in `ai/llm/models.toml`.
  Still open: a provider error during extraction stops the committee
  (KI-02 in [docs/known-issues.md](../known-issues.md)).
- Sprint 3: Gemini answered 503 (high demand), then 429 (free-tier quota). Market research and
  the strategist both use Gemini, so the committee cannot finish and the application stays
  `applied`. Still open: no pause before the retry, no second provider for these agents
  (KI-01 in [docs/known-issues.md](../known-issues.md)).
  The Sprint 3 record (`2026-11-29-1909.md`) was therefore made with the stub committee; the same 8 steps had
  passed with the AI agents earlier that day (AL-2026-0125, checked by hand on the chain).
