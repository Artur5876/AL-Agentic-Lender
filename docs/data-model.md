# AL data model (US-301) — draft v0.1 for team agreement

Status: **draft, not yet agreed.**

## 1. Three rules that everything else follows

1. **Clients read Firestore directly; clients write through the API.**
   Mobile and web use Firestore listeners for live data (US-132, US-211). Anything that changes an
   application (create, status change, decision, payment) goes through the Python API (US-311).
   The API writes with the Firebase Admin SDK, which bypasses security rules, so the rules can simply
   say "clients may not write applications". This is what makes the state machine (US-302) impossible
   to skip.
   Exceptions (direct client writes, checked by security rules): the borrower's own `users` profile at
   registration (US-101), chat messages (US-141/255), support requests (US-161) and reviews (US-162).
2. **Roles live in the Firebase Auth token as a custom claim `role`.**
   Values: `broker`, `underwriter`. A user with no claim is a `borrower`. Claims can only be set with
   the Admin SDK (backend or seed script), so nobody can promote themselves. The `users/{uid}.role`
   field is a copy for display only; security decisions never use it.
3. **Field names are camelCase; money is in euro as numbers; timestamps are Firestore timestamps
   set by the server.** Percentages are stored as fractions (0.882 = 88.2%). Status values are the
   lowercase codes in section 3, never display text.

## 2. Collections

| Collection | Who writes | Who reads | Sprint |
|---|---|---|---|
| `users/{uid}` | Borrower creates own (rules); seed script for staff | Owner; underwriters | S1 |
| `applications/{applicationId}` | API only | Borrower (own), broker (assigned), underwriters | S1 |
| `applications/{id}/messages/{messageId}` | Borrower and staff of that application (rules) | Same | S3 |
| `valuations/{valuationId}` | API only | Requester; staff | S1 |
| `deliberations/{applicationId}` + `/steps/{stepId}` | API / AI engine only | Staff who can see the application | S2 |
| `decisions/{decisionId}` | API only | Staff who can see the application | S2 |
| `payments/{paymentId}` | API only (after Stripe confirms) | Owner; underwriters | S3 |
| `supportRequests/{id}` | Borrower creates own (rules) | Owner; staff | S3 |
| `reviews/{id}` | Borrower creates own (rules) | Owner; staff (brokers + underwriters) | S3 |
| `counters/{name}` | API only | Nobody | S1 |

Messages are a subcollection of the application (not a top-level `messages` collection as listed in
the backlog) so that they automatically have the same readers as the application.
`supportRequests` is added because US-161 needs it and the backlog list did not include it.

### 2.1 `users/{uid}` — S1

| Field | Type | Notes |
|---|---|---|
| `uid` | string | Same as the document ID and the Firebase Auth UID |
| `email` | string | Must equal the email in the sign-in token |
| `displayName` | string | Shown in the portal and messages |
| `role` | string | Display copy only. Borrowers must write `"borrower"` |
| `createdAt` | timestamp | Must be `FieldValue.serverTimestamp()` |

Borrower registration (US-101): create the Firebase Auth account, then create this document with the
user's own UID. The security rules reject any other role or extra fields.
Staff accounts (brokers, underwriters) are created only by `scripts/seed_emulator.py` (later an admin script).

### 2.2 `applications/{applicationId}` — S1

The document ID is the human reference, e.g. `AL-2026-0117` (matches the mock-up URLs).

| Field | Type | Set by | Notes |
|---|---|---|---|
| `reference` | string | API | Same as document ID |
| `borrowerId` | string | API | UID from the caller's token |
| `borrowerName` | string | API | Copied so the pipeline needs no extra read |
| `brokerId` | string or null | API | Assigned broker UID (US-304). At submission: the optional `brokerId` in the request, else `AL_DEFAULT_BROKER_UID`, else null. Changed only by an underwriter via `POST /applications/{id}/broker`. Must be a user whose `users/{uid}.role` is `broker` (only the Admin SDK can write that role). Not part of the audit hash, so reassigning never breaks US-332 |
| `status` | string | API | Code from section 3 |
| `statusHistory` | array of map | API | `{status, at, by, role, reason}` appended on every change |
| `buyerType` | string | client input | `first_time` or `subsequent` |
| `limitedBy` | string | calculation module (US-410) | `lti` or `deposit` |
| `financials` | map | client input | `grossAnnualIncome`, `monthlyDebts`, `deposit`, `loanAmount`, `termYears` |
| `property` | map | client input | `county`, `floorAreaM2`, `bedrooms`, `propertyType`, `ber`, `askingPrice` |
| `valuation` | map or null | API | Copy of the valuation used: `valuationId`, `estimate`, `low`, `high`, `modelVersion` |
| `metrics` | map | API (US-410) | `lti`, `ltv`, `dti`, `stressedDti`, `monthlyRepayment`, and `checks` (`ltiOk`, `ltvOk`, `dtiOk`, `stressedDtiOk`). `lti`/`dti`/`stressedDti` are null when income is 0. Seed documents use the same calculation module (US-604). Since US-405 also `approvalLikelihood`: `{score` 0–100, `band` `high`/`medium`/`low`, `indicative: true`, `note`, `reasons[]`, `version}`, an indicative rule-based score from LTI/LTV/DTI (`ai/calc/likelihood.py`), not a lending decision. Older documents have no `approvalLikelihood` |
| `greenIncentive` | map | API (US-501), at submission | Green Mortgage preview for US-502: `qualifies` (bool, BER A1–B3), `ber`, `discountBps` (25 or 0), `baseAprBps` (390), `aprBps` (365 or 390). The contract applies the same rule at mint; `metrics` are **not** recomputed with the discount. Not part of the audit record |
| `riskTier` | string or null | open decision | `low`, `medium`, `high`. Who sets it is not in the backlog — see section 5 |
| `aiRecommendation` | map or null | API (US-313/414) | `decision`, `deliberationId` (= application ID), `completedAt`. Null while `applied`; set with the move to `ai_deliberated` (section 2.4) |
| `decision` | map or null | API (US-251/252) | Latest underwriter decision: `outcome` (the status code), `reason` (null for approval), `by` (UID), `at`. Full history in `decisions` (section 2.5) |
| `loanNote` | map or null | API (US-251/321/331) | Set only on `underwriter_approved`: `tokenId` (int), `txHash` (mint tx, `0x…`), `auditHash` (64 hex, SHA-256 of the audit record), `auditTxHash` (`0x…`), `chainStatus` (`minted` → `funded` → `closed`, follows the status, US-323), `chainStatusTxHash` (`0x…`, the last `setStatus` tx; absent while `minted`), `aprBps` (int, **final** rate from the `LoanMinted` event), `baseAprBps` (int), `greenDiscountBps` (int, 25 or 0; US-501) |
| `mintClaim` | map or null (absent until the first approval attempt) | API only (KI-12) | `{by` (underwriter UID), `at` (timestamp)`}`: set by `claim_for_mint` in one transaction just before an approval mints the loan note; cleared (`null`) by the decision transaction, or released after a failed mint. While it is younger than 5 minutes every other decision on the application gets `409 decision_in_progress`; an older claim is treated as abandoned and taken over. Not returned by the API and not in the audit record |
| `payment` | map or null | API (US-151) | Set only after the backend confirmed a Stripe (test mode) payment: `status` (`paid`), `paymentId` (= the `payments/{paymentId}` document ID = Stripe PaymentIntent ID). One successful payment per application; never changes `status`; not in the audit record |
| `createdAt`, `updatedAt` | timestamp | API | Server time |

Allowed input values:
- `county`: the 26 counties of Ireland, spelled as in `backend/app/models.py` (e.g. `Cork`, `Dublin`).
- `propertyType`: `apartment`, `terraced`, `semi_detached`, `detached`, `bungalow`.
- `ber`: `A1 A2 A3 B1 B2 B3 C1 C2 C3 D1 D2 E1 E2 F G`.
- `termYears`: 5–35. All money amounts ≥ 0; `loanAmount` and `askingPrice` > 0.

### 2.3 `valuations/{valuationId}` — S1

`inputs` (the property map without asking price), `estimate`, `low`, `high`, `modelVersion`,
`requestedBy` (UID), `createdAt`. The mobile app sends the `valuationId` with the application, and the
API copies the result into `applications/{id}.valuation`.

### 2.4 `deliberations/{applicationId}` + `steps/{stepId}` — S2 (US-313)

Written by the API only, in **one transaction** together with the status change
`applied → ai_deliberated` (actor `system`) and `applications/{id}.aiRecommendation`.
If the committee fails or returns an invalid result, nothing is written, the status stays
`applied` and the error is logged with the application ID.

`deliberations/{applicationId}`:

| Field | Type | Notes |
|---|---|---|
| `applicationId` | string | Same as the document ID |
| `status` | string | `completed` (failed runs are not stored in S2) |
| `startedAt`, `completedAt` | timestamp | Server time around the committee run |
| `finalDecision` | string | `approve`, `conditionally_approve` or `decline` |
| `creditMemo` | string | Committee's written summary |
| `isStub` | bool | `true` = placeholder committee, not real AI advice. Clients must label it |

`deliberations/{applicationId}/steps/{stepId}`: one document per agent. `stepId` is
`01-affordability`, `02-valuation`, `03-market_research`, `04-underwriting_strategist`
(sorting by ID gives the order).

| Field | Type | Notes |
|---|---|---|
| `agent` | string | `affordability`, `valuation`, `market_research`, `underwriting_strategist` |
| `model` | string | Model name/version used by that agent (`stub-committee-0` for the stub) |
| `output` | map | The agent's structured output. Figures are copied from the calculation module, never computed by an LLM (market figures: see below) |
| `reasoning` | string | The agent's explanation |
| `timestamp` | string | ISO 8601, UTC, e.g. `2026-11-13T14:02:11.123456+00:00` |

**`market_research` step (US-413).** `output.figures` has one entry per figure
(`ecb_deposit_rate`, `irish_mortgage_rate`, `house_price_growth`): `label`, `value` (%),
`source` (URL), `sourceTitle`, `published` (date shown by the search result, or the date a
saved value was checked), `retrievedAt` (ISO time of the search, `null` for a saved value)
and `fallback` (`true` = saved value from `ai/research/fallback.toml`, because search failed
or the figure could not be checked in its snippet). `output.flags`: `rateAboveAssumption`,
`hotMarket`, `usedFallback` (list of figure keys). Its verdict is `acceptable` or
`caution`, never a decline. These figures come from web search (Serper, `AL_SERPER_API_KEY`)
and are checked by code; the LLM only points to where a number is written.

The AI lead may add extra step fields (e.g. `promptVersion`, `input`, `verdict` for US-415);
the API stores them as given.

**Committee contract (US-313 ↔ US-414).** The backend calls `run_committee(application: dict) -> dict`
(`backend/app/integrations.py`, stub until `ai/committee.py` exists) and validates the result with
`validate_committee_result`:

```json
{
  "decision": "approve | conditionally_approve | decline",
  "creditMemo": "string",
  "isStub": false,
  "steps": [
    {"agent": "affordability", "model": "...", "output": {}, "reasoning": "...",
     "timestamp": "2026-11-13T14:02:11+00:00"}
  ]
}
```

`steps` must contain each of the four agents exactly once, with all five fields of the right type
and a UTC timestamp. The committee does not use Firebase; the backend saves the result.

### 2.5 `decisions/{decisionId}` — S2 (US-251/252 backend, US-331)

One document per underwriter decision (`underwriter_approved`, `conditionally_approved`,
`declined`), auto ID. Written by the API in the **same transaction** as the status change and
`applications/{id}.decision` / `.loanNote`.

| Field | Type | Notes |
|---|---|---|
| `applicationId` | string | |
| `brokerId` | string or null | Copied from the application so the security rules need no extra read |
| `outcome` | string | The new status code |
| `reason` | string or null | Required for `conditionally_approved` and `declined` |
| `by` | string | Underwriter UID |
| `at` | timestamp | Server time |
| `auditHash` | string or null | Approval only: same as `loanNote.auditHash` |
| `auditTxHash` | string or null | Approval only: transaction that stored the hash on-chain |

**Approval mints a loan note (US-321, US-331).** Before the status changes, the API:
0. takes the mint claim (`mintClaim`, KI-12): one transaction re-reads the application, checks
   that approval is still allowed and that no other claim is active, and sets `{by, at}`,
1. builds the **audit record v2** `{auditVersion: 2, applicationId, borrowerId, borrowerName,
   buyerType, financials, property, decision: {outcome, reason, by, at}, creditMemo, valuation,
   metrics}` (`financials` and `property` are the whole maps; `creditMemo` from
   `deliberations/{id}`, null if none). Not in it, because they legitimately change after
   approval: `status`, `statusHistory`, `loanNote`, `payment`, `brokerId`, `riskTier`,
   `aiRecommendation`, `greenIncentive`, `updatedAt`, `mintClaim`. Loan notes minted with the
   v1 record (applicationId, decision, creditMemo, valuation, metrics) no longer match,
2. hashes it: `auditHash = SHA-256(canonical_json(record))` (`backend/app/audit.py`: sorted keys,
   compact, UTF-8, datetimes ISO 8601 UTC),
3. mints `LoanNote` to the bank's address with `principalCents = loanAmount × 100`,
   `baseAprBps = 390` (config), `termYears`, `borrowerRef = SHA-256(borrowerId + secret salt)`,
   `berIndex` (0 = A1 … 14 = G); the contract takes 25 bps off for B3 or better (US-501),
4. calls `recordAudit(tokenId, auditHash)`,
5. then writes the status, `decision`, `loanNote` and `decisions/{id}` in one transaction, which
   also clears `mintClaim`.

If step 3 or 4 fails, the API returns `502 mint_failed`, the status stays unchanged and the claim
is released.
To verify a decision later, rebuild the record from Firestore, hash it and compare with
`getAuditHash(tokenId)` on-chain. Conditional approval and decline do not mint.

### 2.6 Later sprints (shape only, owners fill in details)

- `applications/{id}/messages/{messageId}` (US-141/255): `senderId` (= signed-in UID), `senderRole` (= token role),
  `text` (1–2000 chars), `sentAt` (`serverTimestamp()`); no other fields. One thread per application. Read and create:
  the borrower, the assigned broker and underwriters, only while the application exists. No edits or deletes.
  Access follows `brokerId`, so a reassigned broker loses the thread and the new one gets it.
- `supportRequests/{id}` (US-161): `borrowerId` (= own UID), `applicationId` (optional, must be the borrower's own
  application), `category` (`my_application`, `payment`, `account`, `other`), `description` (1–2000 chars),
  `status: "open"`, `createdAt` (`serverTimestamp()`). Borrower creates and reads own (list queries need
  `where borrowerId == myUid`); staff read all. No client edits or deletes. The reference shown to the user is the document ID.
- `reviews/{id}` (US-162): `borrowerId` (= own UID), `rating` (integer 1–5), `comment` (optional, ≤ 1000 chars),
  `createdAt` (`serverTimestamp()`). Borrower creates and reads own; staff (brokers + underwriters) read all. No edits or deletes.
- `payments/{paymentId}` (US-151): document ID = Stripe PaymentIntent ID. `applicationId`, `borrowerId`, `amount`
  (int cents, `9500` = €95.00 fast-track appraisal fee), `currency` (`eur`), `stripePaymentIntentId`, `status`
  (`succeeded`; only confirmed payments are stored), `createdAt` (when the backend confirmed it). Written in the same
  transaction as `applications/{id}.payment`. Clients read only (borrower own, with `where borrowerId == myUid` for lists; underwriters all); only the
  backend writes, after Stripe (test mode) confirms.

## 3. Status codes (lifecycle from backlog section 2.2)

| Code (stored) | Label (shown) | Allowed next | Who may move it there |
|---|---|---|---|
| `applied` | Applied | `ai_deliberated` | system (AI committee via backend) |
| `ai_deliberated` | AI Deliberated | `underwriter_approved`, `conditionally_approved`, `declined` | underwriter |
| `conditionally_approved` | Conditionally Approved | `underwriter_approved`, `declined` | underwriter |
| `underwriter_approved` | Underwriter Approved | `funded` | system or underwriter |
| `funded` | Funded | `closed` | system or underwriter |
| `declined` | Declined | — final | — |
| `closed` | Closed | — final | — |

Declining or conditionally approving requires a written reason (US-252). The single source of this
table in code is `backend/app/lifecycle.py`.

## 4. Queries the clients will run (must match the security rules)

Firestore rejects a query that *could* return a document the user may not read. So:

| Who | Query |
|---|---|
| Borrower | `applications where borrowerId == myUid orderBy createdAt desc` |
| Broker | `applications where brokerId == myUid orderBy updatedAt desc` (the `where` is required) |
| Underwriter | `applications orderBy updatedAt desc` (optionally `where status == ...`) |

Composite indexes for these are in `firebase/firestore.indexes.json`.

## 5. Open decisions for the team call

1. Who sets `riskTier`, and from what? Not defined in the backlog. Proposal: the AI committee result (S2);
   null until then, shown as "—".
2. ~~How a broker gets assigned.~~ Done in S3 (US-304): optional `brokerId` at submission (default
   `AL_DEFAULT_BROKER_UID`), changed by an underwriter with `POST /applications/{id}/broker`.
3. Are the 26 counties enough, or does Dublin need splitting for the valuation model? (AI lead)
   S1: kept at 26 counties, because the Property Price Register gives county, not district,
   for the price levels the model is built on.
4. Does the valuation response also return the asking-price comparison (US-122), so the 10% threshold
   lives in one place? Proposal: yes, from the calculation module (US-410).
