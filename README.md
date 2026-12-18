# AL: Agentic Lender — Group 11

MTU Year 3 Group Project 2026. Academic prototype: synthetic data, test-mode payments, local
blockchain. Not a real lending service. Plan and story IDs: `AL_Product_Backlog_v1.1`.

## Repository layout

| Folder | What | Owner |
|---|---|---|
| `backend/` | FastAPI service: API, state machine, Firestore access | Core lead |
| `firebase/` | Firestore security rules, indexes, emulator config, rules tests | Core lead |
| `scripts/` | Demo-data seed script for the emulators | Core lead |
| `contracts/` | Solidity loan note + audit registry (Sprint 2) | Core lead |
| `ai/` | Valuation model, calculation module, agents | AI lead |
| `mobile/` | Android / Kotlin borrower app | Mobile lead |
| `web/` | React portal for brokers and underwriters | Web lead |
| `docs/` | Data model, API guide, sprint documentation | All |

## Run it locally

### Option A — everything with Docker (US-341)

Needs only Docker (with Compose v2) and git. From a clean clone:

```bash
cp .env.example .env          # first time only; placeholders are fine for local use
docker compose up --build
```

This starts the Firebase emulators, a local anvil chain, a one-shot `deploy` container that
deploys the LoanNote contract (writes `contracts/deployments/local.json`, then exits), and the API
once the deploy has finished. anvil keeps no state, so every `up` is a fresh chain and a fresh deploy.

Emulator UI http://localhost:4000 · API docs http://localhost:8000/docs · chain http://localhost:8545

Check it worked: `docker compose ps -a` shows `deploy` as `Exited (0)` and the others running;
`curl localhost:8000/health` returns `{"status":"ok",...}`. Stop with `docker compose down`.

### Option B — without Docker

Needs Python 3.12+, Node 22+, Java 21+.

```bash
# 1. Firebase emulators (terminal 1)
cd firebase && npm install && npm run emulators

# 2. Backend API (terminal 2)
cd backend
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
export AL_REPOSITORY=firestore AL_DEFAULT_BROKER_UID=broker-ciaran
export FIRESTORE_EMULATOR_HOST=localhost:8080 FIREBASE_AUTH_EMULATOR_HOST=localhost:9099
export PYTHONPATH=../ai          # calculation module + valuation model; Windows: $env:PYTHONPATH="../ai"
uvicorn app.main:app --reload
```

### Rebuild the valuation data and model (AI, optional)

The trained model (`ai/valuation/model.joblib`, `gbr-2`) and the cleaned listings
(`ai/valuation/data/listings.csv`) are committed, so this is only needed to change them. Download
the Ireland House Properties Dataset 2024 (Daft.ie listings, MIT licence) from
kaggle.com/datasets/adnankhalid007/ireland-house-properties-dataset-2024 and save it as
`ai/valuation/data/raw/daft-2024.csv` (not committed), then:

```bash
cd ai && pip install -r requirements.txt
python -m valuation.daft       # clean the export -> data/listings.csv
python -m valuation.train      # model.joblib + data/metrics.json (MAE vs county baseline)
```

Details and results: `docs/final-report-ai.md`. After a retrain, run
`scripts/seed_emulator.py --check-only` (see below) and rebuild the API image
(`docker compose up -d --build`), because the image contains the model.

### Stripe test keys (fast-track fee, US-151)

Payments run in Stripe **test mode only**. In the Stripe dashboard switch on "Test mode", open
Developers → API keys, and put both keys in the git-ignored root `.env` (Docker) — or export them
in the shell for a local `uvicorn` run:

```bash
STRIPE_SECRET_KEY=sk_test_...       # must start with sk_test_
STRIPE_PUBLISHABLE_KEY=pk_test_...  # must start with pk_test_
AL_PAYMENT_MODE=stripe              # "fake" = in-memory provider, tests only
```

Without test keys (or with live keys) the payment endpoints answer `503 payments_not_configured`;
everything else works. Test card: `4242 4242 4242 4242`, any future date, any CVC. Never commit
the keys; the backend never prints them.

### Seed demo data (after the emulators are running)

```bash
backend/.venv/bin/python scripts/seed_emulator.py --check-only   # story check only, writes nothing
export FIRESTORE_EMULATOR_HOST=localhost:8080 FIREBASE_AUTH_EMULATOR_HOST=localhost:9099
backend/.venv/bin/python scripts/seed_emulator.py           # Firestore + Auth only
backend/.venv/bin/python scripts/seed_emulator.py --chain   # + real loan notes (needs the chain)
```

`--chain` needs anvil running with LoanNote deployed (`docker compose up --build`, or
`docker compose up anvil` + `cd contracts && npm run deploy:local`) and `AL_BORROWER_REF_SALT`
set (in `.env` or the shell). It checks the chain before writing anything.

Creates fictional users (password `al-demo-pass`, emulator only) and the 7 applications from
mock-up W-02, one in every status (US-604). The script **wipes the emulators first** and refuses
to run unless both emulator variables are set and the project ID starts with `demo-`.

**Valuations come from the model.** Each application's valuation is computed by the valuation
model (`ai/valuation/model.joblib`) exactly as `POST /valuations` does it, saved in
`valuations/` and linked to the application. The seed contains no valuation numbers, and it
refuses to run if the model is missing (`modelVersion` `stub-0`).

**Story check.** Before anything is wiped, the seed prints a table (ref, status, estimate,
asking, loan, LTV, LTI, failed checks) and stops with exit code 1 if the numbers no longer fit
the W-02 stories: an underwriter_approved / funded / closed application fails a calc-module
check, the declined one passes them all (or its reason doesn't name the failing check), or
Aoife's live-demo application (AL-2026-0117) fails a check. **Re-run the seed (with
`--check-only` first) whenever the valuation model changes.** If the check fails, change the
synthetic loan/deposit values in the script (keep loan + deposit = asking price), never the
valuations.

**Demo figures.** What the demo shows for Aoife (valuation, price check, rate shock, approval
LTV/LTI/DTI) and the endpoint each value comes from: [docs/demo-figures.md](docs/demo-figures.md).

**Audit record v2.** Loan notes minted before the audit record v2 change (Dec 2026) give
`matches: false` in the audit check. Re-run `seed_emulator.py --chain` to re-mint them.

| Login | Role |
|---|---|
| rachel@example.com | underwriter |
| ciaran@example.com, orla@example.com | broker |
| aoife@example.com, sean@example.com, … | borrower |

All data goes through the backend's own code, so it is consistent with what the API would write:
`metrics` from the calculation module, `greenIncentive` (US-501), a stub AI deliberation
(`isStub: true`) for every application past `applied`, and `decision` + `decisions/{id}` for
decided ones. With `--chain`, AL-2026-0115 (approved), -0108 (funded) and -0099 (closed, BER B3,
green rate 3.65 %) are minted through the real approval and US-323 paths, so their
`GET /applications/{id}/audit-check` returns `matches: true`. **Without `--chain` they have
`loanNote: null`** (the script prints a warning); no made-up hashes are ever written.

### Mobile app (Android)

Open the `mobile/AL-Mobile` folder (not the whole repo) in Android Studio and let Gradle sync.
The app reads the API and emulator address from `server.ip` in `mobile/AL-Mobile/local.properties`
(git-ignored; Android Studio creates the file on the first sync). Add one line with your PC's IPv4
address (`ipconfig` on Windows, `ip addr` on Linux), then run the app:

```properties
server.ip=192.168.1.25
```

Without it the app uses `10.0.2.2`, which did not reach the emulators in our tests (KI-33), so set
it even when running on the Android emulator. The PC and the phone or emulator must reach each
other on ports 8000, 8080 and 9099.

## Tests

```bash
cd backend && pytest -q            # state machine + API (no Firebase needed)
cd ai && pytest -q                 # calculation module, PPR cleaning, synthetic data, model
cd firebase && npm run test:rules  # security rules against the Firestore emulator (needs Java 21+)
cd contracts && npm test           # LoanNote contract on the in-process Hardhat network (no node needed)
cd mobile/AL-Mobile && bash ./gradlew testDebugUnitTest   # mobile unit tests (JDK 17+, Android SDK)
```

Run each from its own folder: the Python import paths are set in that folder's `pyproject.toml`.
For the mobile tests, set `ANDROID_HOME` (e.g. `~/Android/Sdk`) or open the project once in Android Studio.
GitHub Actions runs all of them, plus the web build, on every pull request (`.github/workflows/ci.yml`).

**End-to-end test (US-605).** With the Docker stack running and seeded,
`python scripts/e2e_main_scenario.py --agents` runs the main scenario (apply → AI committee →
approve → loan note minted → audit hash checked) and writes a report to `docs/e2e/`. It needs
Docker, so CI does not run it; it is run and recorded before each sprint review. See
[docs/e2e/README.md](docs/e2e/README.md).

## Known issues

Functions that do not work fully to specification, with severity, affected story and owner:
[docs/known-issues.md](docs/known-issues.md) (US-607). Add a row when you find one; remove it
when it is fixed.

## Rules for everyone

- Work on a branch, open a pull request, get one review before merging to `main` (Definition of Done).
- Never commit `.env`, service-account JSON files, API keys or wallet keys. Copy `.env.example`.
- Synthetic data only. Stripe test mode only.
- Read `docs/data-model.md` before writing to Firestore, and `docs/api.md` before calling the API.

## AI assistance

Parts of this project were written with Claude Code. All AI-assisted code and documents were
reviewed, tested and approved by the team member who committed them.
