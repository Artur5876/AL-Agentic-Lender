# AL: Agentic Lender — Sprint 1 document (Group 11)

Sprint 1, weeks 3–5. Sprint goal (backlog section 5): *a borrower can register, get an ML
property valuation and submit an application that appears in the broker/underwriter pipeline;
data model, state machine, security rules and API running.* Planned: 19 stories, 67 points.

Status values are left as **TBC** until the Scrum Master confirms them with each owner at the
sprint review.

## a) Sprint backlog

From `AL_Product_Backlog_v1.1`, section 8 (every story with Sprint = S1).

| ID | Title | Pts | Owner | Status |
|---|---|---|---|---|
| US-101 | Register with email and password | 3 | Mobile | TBC |
| US-102 | Log in and log out | 2 | Mobile | TBC |
| US-112 | Submit a loan application for a property | 5 | Mobile | TBC |
| US-121 | Enter property details and get a fair-value estimate | 5 | Mobile | TBC |
| US-201 | Portal login with a role-based view | 3 | Web | TBC |
| US-202 | Broker sees only own referred files | 3 | Web | TBC |
| US-203 | Underwriter has portfolio-wide access and sign-off | 2 | Web | TBC |
| US-211 | Queue of incoming applications | 5 | Web | TBC |
| US-212 | Group / filter the queue by status, LTV band and risk tier | 3 | Web | TBC |
| US-301 | Documented Firestore data model | 3 | Core | TBC |
| US-302 | Lifecycle enforced as a state machine | 5 | Core | TBC |
| US-303 | Role-based security rules | 5 | Core | TBC |
| US-311 | Documented REST API | 5 | Core | TBC |
| US-401 | Cleaned housing dataset | 3 | AI | TBC |
| US-402 | Valuation model that beats a baseline | 5 | AI | TBC |
| US-403 | Valuation endpoint | 3 | AI | TBC |
| US-410 | Tested calculation module (LTI, LTV, DTI, repayments) | 5 | AI | TBC |
| US-602 | Tests run automatically on GitHub | 2 | All | TBC |
| | **Total** | **67** | | |

US-341 (one-command local start) is a Sprint 0 story. Its test results are reported in
section c) because the Sprint 1 end-to-end test depends on it.

## b) Use cases

### UC-F1.1 Register / log in (US-101, US-102)

Completed 18 Dec 2026 from the Sprint 1 code by Artur; check by Eoin pending.

| | |
|---|---|
| **Actor** | Borrower (Android app) |
| **Precondition** | App installed; Auth and Firestore reachable (emulators in local work) |
| **Main flow** | 1. Borrower opens M-01 and chooses Register. 2. Enters email and password (≥ 8 characters). 3. App creates the Firebase Auth account. 4. App writes `users/{uid}` with `uid`, `email`, `displayName`, `role: "borrower"`, `createdAt` (server time). 5. Borrower is signed in and stays signed in after restart until logout. |
| **Alternative flows** | A1 Invalid email or weak password: clear message, nothing created. A2 Wrong credentials at login: error message. A3 Profile write rejected by the security rules: error shown, borrower cannot continue. |
| **Postcondition** | Auth account and borrower profile exist |
| **Sprint 1 code** | Steps 1–4 and A1–A3 as written (`RegisterScreen.kt`, `LoginScreen.kt` at `394745b`). Step 5 only in part: the Firebase SDK keeps the session, but the app always opened the login screen after a restart. Sprint 1: not yet; done in Sprint 3 (start screen from `currentUser`, Logout in the top bar, a70a5e8) |

### UC-F1.2 Submit a loan application (US-112)

Completed 18 Dec 2026 from the Sprint 1 code by Artur; check by Eoin pending.

| | |
|---|---|
| **Actor** | Borrower |
| **Precondition** | Signed in; optionally has a `valuationId` from UC-F1.3 |
| **Main flow** | 1. Borrower fills M-03: buyer type, income, debts, deposit, loan amount, term. 2. App sends `POST /applications` with the ID token and the property from M-02. 3. API validates, stores the application with status Applied and returns its reference (e.g. `AL-2026-0122`). 4. App shows the reference and status. |
| **Alternative flows** | A1 Invalid field: API returns 422 with the field name; app highlights it. A2 Token missing/expired: 401, app asks the borrower to sign in again. A3 `valuationId` not the borrower's: 400 `bad_valuation`. |
| **Postcondition** | Application in Firestore with status `applied`; visible in the web pipeline (UC-F2.2) |
| **Sprint 1 code** | As written (`LoanApplicationScreen.kt`, `ApplicationRepository.kt` at `394745b`). The form needs a valuation from M-02 first and takes the property from there. A1: field details from the 422 are shown under the matching field. A2: with no signed-in user the app says "Sign in before submitting an application."; any other 401 shows the API message, it does not open the login screen |

US-111 (affordability) belongs to this feature but is a Sprint 2 story.

### UC-F1.3 Fair-price property checker (US-121)

Completed 18 Dec 2026 from the Sprint 1 code by Artur; check by Eoin pending.

| | |
|---|---|
| **Actor** | Borrower |
| **Main flow** | 1. Borrower enters county, floor area, bedrooms, property type, BER on M-02. 2. App validates the inputs (known counties, BER A1–G). 3. App calls `POST /valuations`. 4. App shows estimate, range and model version, with a loading state while waiting. |
| **Alternative flows** | A1 Invalid input: message, no call. A2 API error: error state with retry. A3 Response has `isStub: true`: app labels the numbers as placeholder values. |
| **Postcondition** | A `valuationId` the borrower can attach to the application |
| **Sprint 1 code** | Steps 1–4 as written (`PropertyCheckerScreen.kt` at `394745b`): dropdowns with the 26 counties, 5 property types and 15 BER values; the asking price is entered here too and carried to M-03. A1 as written. A2: the error is shown ("API Error <code>"); there is no separate retry button, the borrower presses the button again. A3: not done, the app does not show `isStub` (not added later either; since US-403 the API returns the model with `isStub: false`) |

US-122 (asking-price comparison) is a Sprint 2 story.

### UC-F2.1 Role-based portal access (US-201, US-202, US-203)

Completed 18 Dec 2026 from the Sprint 1 code by Artur; check by Ronel pending.

| | |
|---|---|
| **Actors** | Broker, Underwriter |
| **Main flow** | 1. User signs in on W-01. 2. Portal reads the `role` custom claim from the ID token. 3. Broker is routed to a pipeline of only their assigned files; underwriter to the full pipeline with decision controls. |
| **Alternative flows** | A1 User has no role (a borrower): sent to a "no access" page. A2 Broker tries to read a file assigned to another broker: denied by the Firestore rules, not only hidden in the UI. |
| **Postcondition** | User sees only the tools and data for their role |
| **Sprint 1 code** | As written (`auth.tsx`, `ProtectedRoute.tsx`, `NoAccess.tsx`, `useApplications.ts` at `394745b`). A2 is enforced by the Firestore rules: Core rules tests TC-303-03 and TC-303-04 passed on 25 Oct |

### UC-F2.2 Origination pipeline (US-211, US-212)

Completed 18 Dec 2026 from the Sprint 1 code by Artur; check by Ronel pending.

| | |
|---|---|
| **Actors** | Broker, Underwriter |
| **Main flow** | 1. W-02 opens a live Firestore query (broker: `where brokerId == uid`). 2. Table shows applicant, property, amount, LTV, risk tier, status. 3. New or changed applications appear without a reload. 4. User filters by status, LTV band (≤ 80 %, 80–90 %, > 90 %) and risk tier. |
| **Alternative flows** | A1 `metrics` or `riskTier` still null: shown as "—" / "unknown" band. A2 Query rejected (missing index or rule): error message. |
| **Sprint 1 code** | As written (`Queue.tsx`, `useApplications.ts`, `types.ts` at `394745b`). The LTV band filter also has "Unknown". A2 shows "Could not load applications: <message>". The underwriter's Approve / Decline buttons (US-203) are on the same screen |

### UC-F3.1 Manage application lifecycle (US-301, US-302, US-303, US-304)

| | |
|---|---|
| **Actors** | Borrower, Broker, Underwriter, System (backend / AI committee) |
| **Precondition** | User signed in; role taken from the sign-in token |
| **Main flow** | 1. Borrower submits an application → status Applied. 2. System runs the AI committee → AI Deliberated. 3. Underwriter approves, conditionally approves or declines (reason required for the last two). 4. System/underwriter marks Funded, then Closed. Every change is appended to the status history. |
| **Alternative flows** | A1 Invalid move (e.g. Applied → Funded): rejected, status unchanged. A2 Actor not allowed (broker tries to decide): rejected. A3 Decline without reason: rejected. A4 Two underwriters act at once: exactly one change is applied. |
| **Postcondition** | Status and history stored in Firestore; all clients see the change live |

### UC-F3.2 Submit and read through the API (US-311, US-312)

| | |
|---|---|
| **Actors** | Borrower (mobile), Broker / Underwriter (web) |
| **Main flow** | 1. Client sends request with Firebase ID token. 2. API verifies token and role. 3. API validates input. 4. API writes to Firestore and returns the stored record. |
| **Alternative flows** | Missing/invalid token → 401. Wrong role → 403. Invalid input → 422 listing the fields. Not found / not yours → 404. |

### UC-F3.5 Start the local system (US-341, Sprint 0)

| | |
|---|---|
| **Actor** | Developer |
| **Main flow** | 1. Clone repo. 2. `docker compose up --build`. 3. Run seed script. 4. Open emulator UI, API docs, chain RPC. |
| **Alternative flow** | Port in use → change the port mapping in `docker-compose.yml`. |

### UC-F4.1 Property valuation (US-401, US-402, US-403)

| | |
|---|---|
| **Actors** | AI developer (training); client app (prediction) |
| **Main flow** | 1. AI developer cleans the Property Price Register with a reproducible script and generates synthetic listings on its county medians. 2. Trains a regression model and compares it with the baseline (median price per county) on held-out data, reporting MAE for both. 3. The model is loaded by the backend; `POST /valuations` returns estimate, range and model version. |
| **Alternative flows** | A1 Invalid input (unknown county, BER "Z9"): 422. A2 Model not loaded: the endpoint returns the stub with `isStub: true`. |

### UC-F4.2 Calculation module (US-410)

| | |
|---|---|
| **Actors** | Backend, AI agents, both front ends (through the API) |
| **Main flow** | 1. Backend passes the application to the calculation module. 2. Module returns LTI, LTV (against the lower of price and valuation), DTI, stressed DTI and monthly repayment, plus pass/fail checks against configurable Central Bank limits. 3. Backend stores them in `applications/{id}.metrics`. |
| **Alternative flows** | A1 Zero income: LTI and DTI are null and the checks fail. |

### UC-F6.1 Repository and automatic tests (US-601, US-602, US-603)

Completed 18 Dec 2026 from the Sprint 1 records by Artur (Core, owner of US-602).

| | |
|---|---|
| **Actor** | Any team member |
| **Main flow** | 1. Member pushes a branch and opens a pull request. 2. GitHub Actions runs the backend, ai, Firestore rules and web jobs. 3. The PR shows a green tick per job, or a red cross naming the folder that broke. 4. Reviewer merges only when the checks pass. |
| **Alternative flow** | A job fails: the author fixes it on the same branch and the checks run again. |
| **Sprint 1 record** | `.github/workflows/ci.yml` (ca0494c): the four jobs run on every pull request and on pushes to `main`. PR #5, Actions run 40192186971: all four green (TC-602-01, TC-602-02). Step 4 is the README rule "get one review before merging"; no branch protection setting is recorded in Sprint 1. Only US-602 is a Sprint 1 story. Mobile unit tests and the contracts were added to CI in Sprint 3 (c7f02de) |

## c) Per-story details

Mock-up screens: `AL_Mockup_Prototype_v1` — M-01 Login/register, M-02 Property checker,
M-03 Loan application, W-01 Portal login, W-02 Origination pipeline.

All Core results below come from runs on 25 Oct 2026 on branch `sprint1-core-finish`.

### US-301 Documented Firestore data model (Core)

- **Wire frame:** not applicable (no screen). Design artefact: `docs/data-model.md`.
- **Design:** clients read Firestore directly and write through the API; roles as custom claims;
  camelCase fields; messages as a subcollection of the application; status stored as codes.
- **Implementation notes:** `docs/data-model.md` is still marked "draft, not yet agreed". The
  team sign-off (acceptance criterion 2) is not recorded yet. Open decisions are in its section 5.

| TC | Steps | Expected | Result |
|---|---|---|---|
| TC-301-01 | Each member reviews `data-model.md` against their stories | All fields their screens need exist; sign-off recorded in meeting notes | Not done yet |
| TC-301-02 | Run seed script, read documents from the emulator | Documents match the documented fields and types | Pass for `applications/AL-2026-0122`: `status`, `borrowerId`, `brokerId`, `valuation.valuationId`, `metrics` present as documented. Other collections not checked field by field |

### US-302 Lifecycle state machine (Core)

- **Wire frame:** not applicable. Design: transition table in `backend/app/lifecycle.py` (same as backlog §2.2).
- **Design:** `TRANSITIONS[current][target] = allowed actors`; `check_transition` checks
  move → actor → reason; the repository applies check and write atomically (Firestore
  transaction / lock).
- **Implementation notes:** pure Python, no Firebase imports; 49-pair exhaustive test.
  `cd backend && pytest -q` → **102 passed** (one deprecation warning from Starlette's test client).

| TC | Steps | Expected | Result |
|---|---|---|---|
| TC-302-01 | Check every (current, target) pair (`test_every_pair_matches_backlog`) | Exactly the 8 moves in §2.2 allowed | Pass |
| TC-302-02 | Applied → Funded (`test_skipping_a_stage_is_409`, `test_cannot_fund_before_approval`) | Rejected `invalid_transition` (409) | Pass |
| TC-302-03 | Broker sets Declined (`test_broker_cannot_decide`) | Rejected `actor_not_allowed` (403) | Pass |
| TC-302-04 | Underwriter declines with empty reason (`test_decline_without_reason_is_422`) | Rejected `reason_required` (422) | Pass |
| TC-302-05 | Declined/Closed → any (`test_final_states_have_no_exit`) | Rejected (final states) | Pass |
| TC-302-06 | Approve and Decline at the same moment (`test_concurrent_decisions_only_one_wins`) | One succeeds, one `invalid_transition` | Pass (in-memory repository; not yet run against the Firestore emulator) |

### US-303 Role-based security rules (Core)

- **Wire frame:** not applicable. Design: `firebase/firestore.rules`, role from custom claim, default deny.
- **Implementation notes:** tests in `firebase/tests/rules.test.mjs`, run with
  `npm run test:rules` (Firestore emulator, Java 21) → **35 passed, 0 failed**. Three tests were
  added this sprint for the borrower profile write: the current mobile registration map (no
  `displayName`, no `createdAt`) is rejected, a phone-clock `createdAt` is rejected, and an email
  that differs from the sign-in token is rejected.

| TC | Steps | Expected | Result |
|---|---|---|---|
| TC-303-01 | Anonymous reads an application | Denied | Pass |
| TC-303-02 | Borrower reads own / another's application | Allowed / denied | Pass |
| TC-303-03 | Broker reads assigned / unassigned application | Allowed / denied | Pass |
| TC-303-04 | Broker lists applications with and without `where brokerId == uid` | Allowed / denied | Pass |
| TC-303-05 | Underwriter lists all applications | Allowed | Pass |
| TC-303-06 | Any client creates or updates an application | Denied | Pass |
| TC-303-07 | Borrower registers with role "underwriter", or edits own role | Denied | Pass |
| TC-303-08 | Message on own application / other application / spoofed sender | Allowed / denied / denied | Pass |
| TC-303-09 | Review with rating 5 / 6 | Allowed / denied | Pass |
| TC-303-10 | Profile written without `displayName` and `createdAt` (current mobile registration) | Denied | Pass (denied: "Property displayName is undefined on object") |

### US-311 Documented REST API (Core)

- **Wire frame:** not applicable (API). Design: endpoint table and Mobile quick start in
  `docs/api.md`; live docs at `/docs`.
- **Design:** FastAPI + Pydantic validation; one error shape `{error:{code,message,details}}`;
  repository interface (memory for tests, Firestore for real).
- **Implementation notes:** at the time of this test run valuation and metrics were still
  placeholders in `backend/app/integrations.py` (`estimate_value` returned fixed numbers with
  `modelVersion: "stub-0"`, `compute_metrics` returned `None`); they are now connected, see
  US-403 and US-410. End-to-end test against the emulators: signed in as `aoife@example.com` through
  the Auth emulator REST API, `POST /valuations` → 201 with `isStub: true`,
  `POST /applications` → 201 `AL-2026-0122`, status `applied`, valuation copied, `metrics: null`;
  the document was read back from the Firestore emulator with status `applied`, and the borrower
  could read it with rules on (200).

| TC | Steps | Expected | Result |
|---|---|---|---|
| TC-311-01 | `GET /health` | 200 `{"status":"ok"}` | Pass (`{"status":"ok","repository":"firestore","authMode":"firebase"}`) |
| TC-311-02 | Borrower submits valid application | 201, status `applied`, reference `AL-YYYY-NNNN` | Pass (unit test and live emulator run: `AL-2026-0122`) |
| TC-311-03 | Submit with `termYears` 40 / deposit −1 / unknown field | 422 with the field named | Pass (`test_submit_validation`, `test_unknown_fields_rejected`) |
| TC-311-04 | Submit with no token | 401 `unauthenticated` | Pass (`test_missing_token_is_401_in_standard_format`) |
| TC-311-05 | Broker or underwriter submits | 403 | Pass (`test_only_borrowers_submit`) |
| TC-311-06 | Other borrower / other broker reads application | 404 | Pass (`test_read_access`) |
| TC-311-07 | Valuation with county "Atlantis" or BER "Z9" | 422 | Pass (`test_valuation_rejects_invalid_input`) |
| TC-311-08 | Open `/docs` | Every endpoint listed with request/response schema | Not run this sprint |

### US-341 One-command local start (Core, Sprint 0)

- **Implementation notes:** `docker compose up --build` could not be run on the Core lead's
  machine in this test session (the user is not in the `docker` group). The same services were
  started without Docker (README Option B): Firebase emulators with `npm run emulators`, API with
  `uvicorn`. The seed script then ran successfully.

| TC | Steps | Expected | Result |
|---|---|---|---|
| TC-341-01 | Fresh clone, `docker compose up --build` on each member's machine | Emulator UI :4000, API :8000/docs, chain :8545 respond | Not run (Docker permission on test machine) |
| TC-341-02 | `python scripts/seed_emulator.py` | 10 users and 7 applications visible | Pass (seed output lists 10 users and applications AL-2026-0099 … AL-2026-0121) |
| TC-341-03 | `eth_chainId` call to :8545 | Result `0x7a69` (31337) | Not run (needs Docker) |

### US-602 Tests run automatically on GitHub (All)

- **Wire frame:** not applicable.
- **Design:** `.github/workflows/ci.yml`, triggered on every pull request and on pushes to `main`.
  One job per folder so a failure points straight at the subsystem: `backend` (Python 3.12,
  `pip install -r requirements-dev.txt`, `pytest -q`), `ai` (`pip install -r requirements.txt`,
  `pytest -q`; pandas, numpy and scikit-learn were added for US-401/402), `firebase-rules`
  (Java 21 + Node 22, `npm ci`, `npm run test:rules`), `web` (Node 22, `npm ci`, `npm run build`).
- **Implementation notes:** every command was run locally before the workflow was added
  (Python 3.13, Node 20, Java 21): backend 102 passed; ai 27 passed; rules 35 passed;
  web build succeeded with a warning that the JS bundle is larger than 500 kB.

| TC | Steps | Expected | Result |
|---|---|---|---|
| TC-602-01 | Open a pull request | All four jobs run | Pass (PR #5, Actions run 40192186971) |
| TC-602-02 | All jobs on the Sprint 1 PR | Green | Pass: ai 10 s, backend 17 s, firebase-rules 49 s, web 23 s |
| TC-602-03 | Push a commit that breaks a backend test | `backend` job fails, others still pass | Not run |

The Mobile and Web sections below (US-101 to US-212) were completed on 18 Dec 2026 from the
code at the Sprint 1 end commit `394745b` (25 Oct 2026, read with `git show 394745b:<path>`)
and, for mobile, the Mobile lead's Sprint 1 notes in `docs/sprint1/core-sprint1-docs.md`
(commit e44bed5, 25 Oct 2026). A result is given only where a Sprint 1 record shows it.
Anything built later is marked with its sprint and commit (Sprint 2 ended 15 Nov, Sprint 3 on
29 Nov 2026).

### US-101 Register (Mobile)

Completed 18 Dec 2026 from the Sprint 1 code by Artur; check by Eoin pending.

- **Wire frame:** M-01 (reached from Login with "Create Account").
- **Design:** `screens/RegisterScreen.kt` (Jetpack Compose): display name, email, password,
  confirm password. The app creates the Firebase Auth account first
  (`createUserWithEmailAndPassword`), then writes `users/{uid}` with exactly `uid`, `email`,
  `displayName`, `role: "borrower"` and `createdAt: FieldValue.serverTimestamp()`, the shape the
  Firestore rules accept (US-303). Auth and Firestore go to the emulators (`firebase/FirebaseConfig.kt`).
- **Implementation notes:** checks in order: display name required; email required and valid
  (`Patterns.EMAIL_ADDRESS`); password required and at least 8 characters; confirmation required
  and equal. Firebase errors (for example an email already in use) and a rejected profile write
  are shown as text. On success the app opens M-02. `displayName` and `createdAt` were added on
  25 Oct (6616e7b), after the Core rules test TC-303-10 had rejected the earlier map. Sprint 1
  limits: the emulator address was hard-coded to `192.168.0.50` and passwords were shown as typed;
  both fixed on 10 Dec 2026 (715602e, KI-33 and KI-32).

| TC | Steps | Expected | Result |
|---|---|---|---|
| TC-101-01 | Register with a valid name, email and matching password of 8+ characters | Auth account created; app opens M-02 | Pass (Mobile lead's Sprint 1 notes: verified on the Auth emulator) |
| TC-101-02 | Open `users/{uid}` in the Firestore emulator | Document ID = `uid`; `email`, `displayName`, `role: "borrower"` and a server `createdAt` present | Pass (Sprint 1 notes: profile and required fields verified) |
| TC-101-03 | Blank or invalid email, password under 8 characters, different confirmation | Blocked with a message; nothing created | Not recorded in Sprint 1 (notes: "client validation implemented") |
| TC-101-04 | Register an email already in use | Rejected by Firebase; error shown | Not recorded in Sprint 1 (notes: "implemented") |

### US-102 Log in / log out (Mobile)

Completed 18 Dec 2026 from the Sprint 1 code by Artur; check by Eoin pending.

- **Wire frame:** M-01.
- **Design:** `screens/LoginScreen.kt`: email and password, `signInWithEmailAndPassword` on the
  Auth emulator; the Firebase SDK keeps the session. Logout calls `FirebaseAuth.signOut()`.
- **Implementation notes:** checks email required and valid, password required. Wrong
  credentials ("Invalid email or password") are reported apart from network errors ("Cannot reach
  Firebase Auth emulator at 192.168.0.50:9099"). On success the app opens M-02. Sprint 1 limits:
  navigation always started at the login screen (`startDestination = "login"`), so a kept session
  did not skip it, and the Logout button was on the login screen itself (`TODO US-102` comment).
  Sprint 1: not yet; done in Sprint 3 (start screen from `currentUser`, Logout in the top app bar,
  a70a5e8, 28 Nov). The screen also had a "Test Emulator/API Connectivity" debug button
  (`AuthEmulatorConnectivityTest`), removed on 18 Dec 2026 (80d7481).

| TC | Steps | Expected | Result |
|---|---|---|---|
| TC-102-01 | Sign in as `aoife@example.com` / `al-demo-pass` on the Auth emulator | Signed in; app opens M-02 | Pass (Sprint 1 notes: verified) |
| TC-102-02 | Sign in with a wrong password | Stays signed out; "Invalid email or password" | Not recorded in Sprint 1 (notes: "handling implemented") |
| TC-102-03 | Restart the app after signing in | Still signed in; login screen skipped | Not met in Sprint 1: the notes report that the SDK kept the session, but the app opened the login screen. Done in Sprint 3 (a70a5e8) |
| TC-102-04 | Log out | `currentUser` is null; back on the login screen | Not recorded in Sprint 1 (notes: sign-out call implemented, placement to be confirmed). Logout inside the app: Sprint 3 (a70a5e8) |

### US-112 Submit application (Mobile)

Completed 18 Dec 2026 from the Sprint 1 code by Artur; check by Eoin pending.

- **Wire frame:** M-03.
- **Design:** `screens/LoanApplicationScreen.kt` with `api/ApplicationRepository.kt` and
  `api/ApiService.kt` (Retrofit). The form needs a valuation from M-02 first; the valuation and the
  property (with asking price) are carried over. It sends `POST /applications` with
  `Authorization: Bearer <Firebase ID token>`: `buyerType`, `financials` (gross annual income,
  monthly debts, deposit, loan amount, term), `property` and `valuationId`.
- **Implementation notes:** checks: valuation present, buyer type (first-time / subsequent)
  chosen, income > 0, debts ≥ 0, deposit ≥ 0, loan > 0, term 5–35 years (the API's range). The
  button shows "Submitting…" with a spinner. API errors in the standard shape
  `{error:{code,message,details}}` are shown, with field details under the matching field (for
  example `financials.termYears`). On success the screen shows the reference, `status` and
  `statusLabel`. The API address was hard-coded (`192.168.0.50:8000` in `RetrofitClient.kt`) until
  10 Dec 2026 (715602e). The borrower's own status screen came in Sprint 2 (a2e3116, 13 Nov).

| TC | Steps | Expected | Result |
|---|---|---|---|
| TC-112-01 | Signed in, valuation done, valid financials, Submit | `POST /applications` returns 201 | Pass (Sprint 1 notes: 201 seen in the Docker logs) |
| TC-112-02 | Look at the result | Reference, `status: "applied"` and `statusLabel: "Applied"` shown | Pass (Sprint 1 notes: applied status verified) |
| TC-112-03 | Missing or invalid input, or a value the API rejects | Blocked in the app, or 422 with the field named under it | Not recorded in Sprint 1 (notes: "validation implemented") |
| TC-112-04 | Submit with another borrower's `valuationId` | 400 `bad_valuation` | Not recorded for the app in Sprint 1 (the check is in the API) |

### US-121 Property checker (Mobile)

Completed 18 Dec 2026 from the Sprint 1 code by Artur; check by Eoin pending.

- **Wire frame:** M-02.
- **Design:** `screens/PropertyCheckerScreen.kt`: dropdowns for county (26), property type
  (apartment, terraced, semi-detached, detached, bungalow) and BER (A1–G, 15 values); text fields
  for floor area, bedrooms and asking price. It calls `POST /valuations` with the ID token and
  passes the response (`valuationId`, `estimate`, `low`, `high`, `modelVersion`, `isStub`) and the
  property on to M-03.
- **Implementation notes:** checks county, floor area > 0, bedrooms > 0, property type, BER and
  asking price > 0 before calling. Spinner while waiting; an API error shows "API Error <code>". The
  result card shows estimate, low and high estimate, model version and valuation ID. Changing an
  input clears the old result (`clearValuation()`). `isStub` is not shown (UC-F1.3 A3). When the
  Sprint 1 notes were written the API still returned the stub (`stub-0`); the model was connected
  at the Sprint 1 end (US-403). The asking-price comparison came in Sprint 2 (cc29176, 10 Nov, US-122).

| TC | Steps | Expected | Result |
|---|---|---|---|
| TC-121-01 | Valid property, "Get Fair-Value Estimate" | `POST /valuations` 201 with a `valuationId` | Pass (Sprint 1 notes: 201 seen in the Docker logs) |
| TC-121-02 | Look at the result | Estimate, low/high, model version and valuation ID shown | Pass with the stub (Sprint 1 notes: estimate 380,000, low 360,000, high 400,000, `stub-0`, `isStub: true`) |
| TC-121-03 | Empty county or BER, floor area 0, bedrooms 0, asking price 0 | Blocked with a message; no call | Not recorded in Sprint 1 (notes: "client validation implemented") |
| TC-121-04 | Change an input after a valuation | Old result cleared; a new valuation is needed before M-03 | Not recorded in Sprint 1 (notes: "implemented") |

### US-201 Portal login (Web)

Completed 18 Dec 2026 from the Sprint 1 code by Artur; check by Ronel pending.

- **Wire frame:** W-01.
- **Design:** React + TypeScript + Vite (`web/`). `src/firebase.ts` connects to the Auth and
  Firestore emulators in development. `src/auth.tsx` keeps the user and reads the role from the ID
  token's `role` custom claim (`getIdTokenResult()`); only `broker` and `underwriter` count.
  `components/ProtectedRoute.tsx`: no user → `/login`; no role (a borrower) → `/no-access`.
- **Implementation notes:** `pages/Login.tsx`: email and password, `signInWithEmailAndPassword`,
  then the queue; any failure shows "Sign-in failed. Check your email and password."
  `pages/NoAccess.tsx` says there is no portal access and offers Sign out. Logout signs out and
  reloads `/login`. Commit 0c2e9aa (24 Oct, AL-14).

| TC | Steps | Expected | Result |
|---|---|---|---|
| TC-201-01 | Sign in as `rachel@example.com` (underwriter) | Queue with decision buttons | Not recorded in Sprint 1 |
| TC-201-02 | Sign in as `ciaran@example.com` (broker) | Queue without decision buttons | Not recorded in Sprint 1 |
| TC-201-03 | Sign in as a borrower (`aoife@example.com`) | "No portal access" page | Not recorded in Sprint 1 |
| TC-201-04 | Wrong password | "Sign-in failed…", stays on W-01 | Not recorded in Sprint 1 |
| TC-201-05 | Portal builds in CI | `npm ci` and `npm run build` succeed | Pass (CI `web` job on PR #5, run 40192186971; see US-602) |

### US-202 Broker sees own files only (Web)

Completed 18 Dec 2026 from the Sprint 1 code by Artur; check by Ronel pending.

- **Wire frame:** W-01, W-02.
- **Design:** `hooks/useApplications.ts`: a broker queries `applications` with
  `where brokerId == uid`, ordered by `updatedAt`. The `where` is required, or the Firestore rules
  reject the query: the rules are the real guard, not the UI (UC-F2.1 A2).
- **Implementation notes:** live `onSnapshot` listener; a rejected query shows "Could not load
  applications: …". Commit 0c2e9aa (24 Oct, AL-16).

| TC | Steps | Expected | Result |
|---|---|---|---|
| TC-202-01 | Sign in as broker ciaran, open the queue | Only applications with `brokerId` = ciaran's uid | Not recorded in Sprint 1 |
| TC-202-02 | Broker lists applications with / without `where brokerId == uid` (rules test) | Allowed / denied | Pass (Core rules test TC-303-04, 25 Oct) |
| TC-202-03 | Broker reads an application assigned to another broker (rules test) | Denied | Pass (Core rules test TC-303-03, 25 Oct) |

### US-203 Underwriter portfolio access (Web)

Completed 18 Dec 2026 from the Sprint 1 code by Artur; check by Ronel pending.

- **Wire frame:** W-01, W-02.
- **Design:** an underwriter queries all `applications` (ordered by `updatedAt`). Decisions go
  through the API, never straight to Firestore: `src/api.ts` `decide()` sends
  `POST /applications/{id}/status` with `{to, reason}` and the ID token (84a1f26, 24 Oct); the API
  checks the role and the state machine (US-302).
- **Implementation notes:** Approve and Decline show only for underwriters and only on
  `ai_deliberated` and `conditionally_approved` applications. Decline asks for a reason with
  `window.prompt` (empty: nothing is sent). API errors (403, 409, 422) are shown above the table.
  Sprint 1: no Conditional button and no reason dialog; done in Sprint 2 (c145f46, 14 Nov, AL-25).
  A reason for approvals above 90% LTV: 18 Dec 2026 (web 49382bb, API 5b51f2d, KI-42).

| TC | Steps | Expected | Result |
|---|---|---|---|
| TC-203-01 | Sign in as underwriter rachel, open the queue | All applications listed | Not recorded in Sprint 1 |
| TC-203-02 | Underwriter lists all applications (rules test) | Allowed | Pass (Core rules test TC-303-05, 25 Oct) |
| TC-203-03 | Approve an `ai_deliberated` application | Status Underwriter Approved; the row updates without a reload | Not recorded in Sprint 1 |
| TC-203-04 | Decline, leave the reason empty | Nothing is sent | Not recorded in Sprint 1 |

### US-211 Application queue (Web)

Completed 18 Dec 2026 from the Sprint 1 code by Artur; check by Ronel pending.

- **Wire frame:** W-02.
- **Design:** `pages/Queue.tsx` table: applicant (name and reference), property (type, county,
  asking price), amount, LTV, risk tier, status, and Decision for underwriters. Rows come from the
  live `onSnapshot` listener, so new or changed applications appear without a reload.
- **Implementation notes:** LTV is stored as a fraction and shown as a percentage with one
  decimal; a missing `metrics` or `riskTier` shows "—". The footer shows "Showing X of Y" and says
  that LTV and risk tier show "—" until the backend fills them in. Commit 0c2e9aa (24 Oct, AL-17).

| TC | Steps | Expected | Result |
|---|---|---|---|
| TC-211-01 | Seed the emulators, sign in as rachel | The 7 seeded applications with the columns above | Not recorded in Sprint 1 |
| TC-211-02 | Submit a new application while the queue is open | It appears without a reload | Not recorded in Sprint 1 |
| TC-211-03 | Application with `metrics: null` | LTV and risk tier show "—" | Not recorded in Sprint 1 |

### US-212 Queue filters (Web)

Completed 18 Dec 2026 from the Sprint 1 code by Artur; check by Ronel pending.

- **Wire frame:** W-02.
- **Design:** three filters in `pages/Queue.tsx`, applied in the browser to the live list:
  status, LTV band and risk tier (low, medium, high, or none). Bands from `ltvBand()` in
  `src/types.ts`: ≤ 80% (`ltv <= 0.8`), 80–90% (`ltv <= 0.9`), > 90%, and Unknown when there is no LTV.
- **Implementation notes:** the footer shows how many rows match. Commit 0c2e9aa (24 Oct, AL-18).

| TC | Steps | Expected | Result |
|---|---|---|---|
| TC-212-01 | Filter status = Applied | Only applied rows | Not recorded in Sprint 1 |
| TC-212-02 | Filter LTV band 80–90% | Only rows with 0.8 < LTV ≤ 0.9 | Not recorded in Sprint 1 |
| TC-212-03 | Filter risk tier = none | Only rows without a risk tier | Not recorded in Sprint 1 |

### US-401 Cleaned housing dataset (AI)

- **Wire frame:** not applicable.
- **Design:** hybrid dataset. No open Irish dataset has county, floor area, bedrooms, property
  type and BER together: the Property Price Register (PPR) records only price, address and
  county. So county price levels come from the **real PPR 2025** file, and the other features are
  **synthetic** (README rule "synthetic data only"). Two reproducible scripts in `ai/valuation/`:
  - `ppr.py` cleans PPR and writes `data/county_medians.csv` (median price and number of sales
    per county). Rules: read as Windows-1252 (the euro sign is byte 0x80), parse `€239,000.00`
    to a number, drop sales marked *Not Full Market Price*, drop new dwellings (their price
    excludes VAT, so it is not comparable), drop unknown counties and duplicate sales
    (same date, address and price), drop prices below the 1st or above the 99th percentile
    **within each county** (a €1m sale is normal in Dublin and an outlier in Leitrim).
  - `generate.py` writes `data/listings.csv`: 20,000 listings, fixed seed 11. County is drawn in
    proportion to real PPR sales; property type, bedrooms (by type), floor area (by bedrooms) and
    BER follow fixed distributions. Price = county median × (area / 100 m²)^0.7 × type factor ×
    BER factor × log-normal noise (σ = 0.15). All coefficients are constants at the top of the
    file.
  - Allowed values (`schema.py`) are the same lists as the API (`backend/app/models.py`).
- **Implementation notes:** the raw PPR file is not committed (`ai/valuation/data/raw/` is in
  `.gitignore` and `.dockerignore`); download `PPR-2025.csv` from propertypriceregister.ie,
  then `python -m valuation.ppr` and `python -m valuation.generate` from `ai/`. Cleaning report
  for PPR 2025:

  | Step | Rows |
  |---|---|
  | Raw sales | 62,098 |
  | Not full market price | −3,273 |
  | New dwelling / VAT exclusive | −13,504 |
  | Unknown county | −0 |
  | Duplicate | −38 |
  | Outlier (per county) | −895 |
  | **Clean** | **44,388** |

  Medians range from €175,000 (Donegal) to €482,000 (Dublin, 14,499 sales). In the generated
  data the median by type is apartment €229k, terraced €305k, semi-detached €377k, bungalow
  €358k, detached €500k.

| TC | Steps | Expected | Result |
|---|---|---|---|
| TC-401-01 | Parse PPR prices (`test_parse_price`) | `€395,000.00` → 395000.0, cents kept | Pass |
| TC-401-02 | Each cleaning rule on a two-row table (`test_each_rule_removes_its_row`) | Not-full-market, new dwelling, unknown county and duplicate rows removed and counted | Pass |
| TC-401-03 | Outliers (`test_outliers_are_cut_per_county`) | Lowest and highest 1% per county removed | Pass |
| TC-401-04 | Read a Windows-1252 file (`test_load_raw_reads_cp1252_and_renames`) | Euro sign read, columns renamed | Pass |
| TC-401-05 | County medians (`test_medians_cover_every_county`, `test_medians_fail_when_a_county_is_missing`) | 26 rows; error if a county has no sales | Pass |
| TC-401-06 | Generated data (`test_no_missing_values`, `test_values_match_the_api`) | No gaps; every value accepted by the API; all 26 counties | Pass |
| TC-401-07 | Same seed twice (`test_same_seed_gives_same_data`) | Identical data | Pass |
| TC-401-08 | Price assumptions (`test_prices_follow_the_assumptions`) | Detached > apartment, A1 > G, Dublin > Donegal | Pass |

### US-402 Valuation model that beats a baseline (AI)

- **Wire frame:** not applicable.
- **Design:** `ai/valuation/train.py`. 80/20 train/test split (seed 11). **Baseline:** median
  price of the county, computed on the training part only. **Model:** scikit-learn pipeline,
  one-hot encoding for county, property type and BER (unknown values ignored) plus floor area and
  bedrooms, into a `GradientBoostingRegressor` (300 trees, depth 3, learning rate 0.05) fitted on
  log(price), because the price is a product of factors. **Range:** the 10th and 90th percentile
  of actual / predicted on the test set, so low–high covers 80% of test sales. The script saves
  `model.joblib` (pipeline, version `gbr-1`, range ratios) and `data/metrics.json`.
- **Implementation notes:** results on the 4,000 held-out listings:

  | | Baseline (county median) | Model `gbr-1` |
  |---|---|---|
  | MAE | €101,074 | **€45,027** (55.5% lower) |
  | MAPE | 30.9% | **12.5%** |
  | R² | — | 0.869 |

  Range: 0.82–1.22 × estimate. The model's MAPE is close to the 15% noise put into the data,
  so it learns almost everything that can be learned from these features. The baseline knows
  only the county; the model also uses area, type and BER, which is what the comparison shows.
  Because the features are synthetic, these numbers measure the method, not accuracy on real
  Irish sales. scikit-learn is pinned to 1.9.1 in `ai/` and `backend/`, since a saved model may
  not load in another version.

| TC | Steps | Expected | Result |
|---|---|---|---|
| TC-402-01 | Train on 2,000 listings (`test_model_beats_baseline`) | Model MAE < baseline MAE | Pass |
| TC-402-02 | Predict one house (`test_prediction_has_a_range`) | 0 < low < estimate < high, version `gbr-1` | Pass |
| TC-402-03 | 70 m² vs 180 m² (`test_bigger_house_is_worth_more`) | Bigger house worth more | Pass |
| TC-402-04 | Train twice (`test_same_seed_gives_same_metrics`) | Same metrics | Pass |
| TC-402-05 | Unknown county (`test_unknown_category_does_not_crash`) | Estimate returned, no error | Pass |
| TC-402-06 | Full training, `python -m valuation.train` | Model beats baseline on 4,000 test rows | Pass (table above) |

### US-403 Valuation endpoint (AI)

- **Wire frame:** M-02 (consumer).
- **Design:** `estimate_value()` in `backend/app/integrations.py` loads `model.joblib` once
  (`lru_cache`) and calls `valuation.train.predict`. The endpoint itself (`POST /valuations`)
  did not change: it sets `isStub` from `modelVersion`. If the model file is missing, the old
  fixed stub is returned with `isStub: true` (UC-F4.1 A2). The Docker image now copies
  `ai/valuation` (code and model) and the backend installs the same ML library versions as `ai/`.
- **Implementation notes:** example: Cork, semi-detached, 110 m², 3 bedrooms, B2 →
  estimate €349,000, range €286,000–€425,000, `modelVersion: "gbr-1"`. Checked inside the
  running Docker container (`docker compose up --build`; `/health` ok, `estimate_value` returns
  the numbers above, the raw PPR file is not in the image). Not yet run end to end through the
  Auth emulator with a real token. `cd backend && pytest -q` → **107 passed**.
- Since 14 Dec 2026 (gbr-2, real 2024 listings) the same property gives €342,000; see [docs/demo-figures.md](../demo-figures.md).

| TC | Steps | Expected | Result |
|---|---|---|---|
| TC-403-01 | `POST /valuations` with a valid property (`test_valuation_uses_the_model`) | 201, `isStub: false`, `modelVersion: "gbr-1"`, low < estimate < high | Pass |
| TC-403-02 | Same house in Dublin vs Donegal, 180 vs 70 m² (`test_valuation_depends_on_the_property`) | Dublin and bigger house valued higher | Pass |
| TC-403-03 | Model file missing (`test_valuation_falls_back_to_stub_without_model`) | Stub returned with `isStub: true` | Pass |
| TC-403-04 | County "Atlantis", BER "Z9", area 0, bedrooms −1 (`test_valuation_rejects_invalid_input`) | 422 naming the field | Pass |
| TC-403-05 | Submit an application with the `valuationId` (`test_submit_with_valuation_copies_estimate`) | The model's estimate is copied into the application | Pass |
| TC-403-06 | Model inside Docker | Same estimate as locally | Pass (checked in the container, not through HTTP) |

### US-410 Tested calculation module (AI)

- **Wire frame:** M-03, W-02 (consumers).
- **Design:** `ai/calc/`: `MortgageCalculator.compute_metrics(Application)` returns LTI, LTV,
  DTI, stressed DTI (rate + 2% buffer), monthly repayment and pass/fail checks. LTV uses the lower
  of asking price and valuation. Limits are one `Limits` dataclass (`calc/config.py`): LTI 4.0
  first-time / 3.5 subsequent, LTV 90%, DTI 40%, base APR 4%, stress buffer 2%.
  `Application.from_dict` reads the backend's application document, so the backend calls
  `compute_metrics()` in `integrations.py` and stores the result in `applications/{id}.metrics`.
  Core does not calculate these numbers itself.
- **Implementation notes:** pure Python, standard library only. The backend imports `ai/` through
  `pythonpath = [".", "../ai"]` (tests) and `PYTHONPATH=/app/ai` (Docker; build context is now
  the repository root). Example (the application above with the €349,000 valuation): LTI 3.53,
  LTV 0.96 (fails the 90% limit), DTI 0.24, stressed DTI 0.29, repayment €1,599.34 per month.
  `cd ai && pytest -q` → **45 passed** (27 of them for this module).
- Since 14 Dec 2026 (gbr-2, real 2024 listings) the same property gives €342,000; see [docs/demo-figures.md](../demo-figures.md).

| TC | Steps | Expected | Result |
|---|---|---|---|
| TC-410-01 | Repayment, LTI, LTV, DTI on known numbers (`test_repayment_standard`, `test_lti_standard`, `test_ltv_standard`, `test_dti_standard`) | Match hand calculation | Pass |
| TC-410-02 | LTV with a valuation below the price (`test_property_value_takes_lower`, `test_ltv_with_valuation`) | LTV against the lower value | Pass |
| TC-410-03 | Zero income (`test_lti_zero_income`, `test_dti_zero_income`, `test_zero_income_fails_checks`) | LTI and DTI null, checks fail, no division error | Pass |
| TC-410-04 | Subsequent buyer over 3.5× income (`test_subsequent_buyer_fails_lti`) | LTI check fails | Pass |
| TC-410-05 | Read a backend document (`test_from_dict_reads_every_field`, `test_from_dict_without_valuation`) | All fields read; works without valuation | Pass |
| TC-410-06 | Submit an application through the API (`test_submit_creates_applied_application`) | `metrics` stored with `lti`, `ltv`, `dti`, `stressedDti`, `monthlyRepayment`, `checks` | Pass |
| TC-410-07 | API: LTV with and without valuation, zero income (`test_metrics_use_asking_price_without_valuation`, `test_metrics_use_lower_of_price_and_valuation`, `test_metrics_with_zero_income_fail_checks`) | As TC-410-02/03, through the API | Pass |

## d) Carried to Sprint 2

Based on the code in `develop` on 25 Oct 2026. The Scrum Master confirms the final list at the
sprint review.

Note (18 Dec 2026): this list was made from `develop` at 12:13 on 25 Oct (ca0494c). Later the
same day, before the Sprint 1 end commit (`394745b`), US-101 (profile fields), US-112 (submit
calls `POST /applications`), US-121 (calls `POST /valuations`) and US-401, US-402, US-403 and
US-410 were merged; their sections in c) describe that end state.

| ID | Reason |
|---|---|
| US-101 | Mobile registration writes `users/{uid}` without `displayName` and `createdAt`, so the security rules reject it (TC-303-10). |
| US-112 | Mobile submit is a placeholder (`TODO US-112`, fixed reference `AL-2026-0122`); it does not call `POST /applications` yet. The backend endpoint works. |
| US-121 | Mobile property checker shows fixed numbers and does not call `POST /valuations`; the endpoint itself still returns the stub (depends on US-403). |
| US-401 | No dataset or cleaning script in the repository. |
| US-402 | No trained model or baseline comparison in the repository. |
| US-403 | `estimate_value` in `backend/app/integrations.py` returns fixed numbers (`modelVersion: "stub-0"`). |
| US-410 | Calculation functions, tests and configurable limits are done (`ai/calc`, 27 tests pass), but "exposed through the API" is not: `compute_metrics` returns `None`. |
| US-301 | `docs/data-model.md` still says "draft, not yet agreed"; team sign-off not recorded. |
| US-211 / US-212 | The LTV column and LTV-band filter need `metrics.ltv`, which stays null for new applications until US-410 is connected; `riskTier` is an open decision (data model §5). Web part itself: owner to confirm. |

Not decided from code (owner to confirm at the review): US-102, US-201, US-202, US-203.
US-602: all four CI jobs passed on GitHub for PR #5; done once that PR is merged.

## e) Retrospective

### What went well

### What didn't go well

### Actions for Sprint 2
