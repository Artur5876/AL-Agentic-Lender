# Known issues (US-607)

Functions that do not work fully to specification at the end of Sprint 3. Each issue has a
description, a severity, the story it affects, an owner and a workaround where there is one.
Fixed issues are removed from this list, not struck through.

Checked against `develop` on 29 Nov 2026. Sources: Core known issues (`docs/sprint2/core-sprint2.md`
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
| KI-04 | The valuation model (`gbr-1`) is trained on synthetic listings built from PPR county medians (the PPR has no floor area, bedrooms or BER). Its MAPE of 12.5% is measured on that synthetic test set, not on real sales. | Medium | US-401, US-402 | AI | The estimate is a guide; the underwriter decides |
| KI-05 | Market figures: the agent takes the number written in the search snippets, which is not always the newest release (for example August instead of September). The saved fallback figures in `ai/research/fallback.toml` are updated by hand and get old. | Low | US-413 | AI | Every figure is stored with its source and date |
| KI-06 | The approval likelihood is a fixed rule from LTI, LTV and DTI, not calibrated on real lending outcomes. | Low | US-405 | AI | Labelled "indicative only" wherever it is shown |
| KI-07 | The valuation agent runs a local model (`llama3.2:3b`) on CPU, so one committee run takes about 2–3 minutes. | Low | US-421 | AI | — |
| KI-08 | The end-to-end test needs Docker and LLM keys, so CI does not run it; it is run by hand before each review. | Low | US-605 | All | See `docs/e2e/README.md` |

## Core: API, database, blockchain

| ID | Description | Severity | Story | Owner | Workaround |
|---|---|---|---|---|---|
| KI-09 | Base APR mismatch (decision D6, open): the calculation module uses 4.00% for metrics and repayments; the loan note default is 3.90% (`AL_DEFAULT_APR_BPS`). | Medium | US-410, US-321 | Core + AI | — |
| KI-10 | If the chain write succeeds and the Firestore write then fails (approval, funded or closed), the chain is ahead of Firestore. Logged at CRITICAL with the application ID, tokenId and tx hashes; not repaired automatically. | Medium | US-321, US-323 | Core | Repair by hand from the log |
| KI-11 | If the mint succeeds but `recordAudit` fails, the token has no audit hash and the audit check reports `matches: false`. Logged as orphaned. | Medium | US-331, US-332 | Core | — |
| KI-12 | Two approvals at exactly the same moment could both mint; only one status change wins, so the other token becomes KI-10. | Low | US-251, US-321 | Core | — |
| KI-13 | After the ABI change, an old `contracts/deployments/local.json` gives `mint_failed` until the contract is deployed again. | Low | US-321, US-341 | Core | `docker compose up --build` |
| KI-14 | Applications created before US-501 have `greenIncentive: null`. | Low | US-501 | Core | Only older demo data is affected |
| KI-15 | Seed data: step timestamps in the stub deliberation use the real time, not the back-dated seed time; `riskTier` is set by hand (open decision, `docs/data-model.md` §5). | Low | US-604 | Core | — |
| KI-16 | Seed data and backend tests use the stub committee (`isStub: true`), not the AI agents. | Low | US-604, US-414 | Core | Clients label stub results as placeholder advice |
| KI-17 | Nothing moves an application to `funded` automatically; paying the appraisal fee does not change the status. | Low | US-323, US-151 | Core | The underwriter sets `funded` |
| KI-18 | Revoked or disabled Firebase users are rejected only when their ID token expires (revocation is not checked). | Low | US-312 | Core | Tokens expire after one hour |

## Payments (US-151)

| ID | Description | Severity | Story | Owner | Workaround |
|---|---|---|---|---|---|
| KI-19 | There is no Stripe webhook: if the app closes after the payment succeeds and before it is confirmed, Stripe has the money but Firestore does not. | Medium | US-151 | Mobile + Core | Confirm is safe to repeat; the app retries it on next open |
| KI-20 | Two payments started in parallel and both paid: one is recorded, the other gets 409 and a WARNING log; the refund is manual. | Low | US-151 | Core | Refund in the Stripe dashboard |
| KI-21 | Not yet run against real Stripe test keys; only the fake provider and the emulators were tested. | Medium | US-151 | Core | — |

## Mobile app and web portal

| ID | Description | Severity | Story | Owner | Workaround |
|---|---|---|---|---|---|
<<<<<<< HEAD
| — | To be filled by the Mobile and Web leads before the final submission. | | | Mobile, Web | |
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
=======
| KI-22 | Mobile fee payment (US-151) is tested only without Stripe keys (503 message, no button on declined applications). The 4242 card payment, the "paid" state and the retry after closing the app are not yet run against real Stripe test keys (see KI-21). | Medium | US-151 | Mobile | Test with test keys before the demo |
| KI-23 | The password boxes on Register and Login show the password as it is typed instead of hiding it. | Medium | US-101, US-102 | Mobile | — |
| KI-24 | The API and emulator address is hard-coded to `192.168.0.50` (`RetrofitClient.kt`, `FirebaseConfig.kt`) and plain HTTP is allowed, so each machine has to edit it. Local demo only. | Medium | US-102, US-111, US-112, US-121 | Mobile | Change the IP to the PC's IPv4 address; don't commit it |
| KI-25 | Only tested on one Android emulator (Android 17, API 37). Not tested on a real phone or on Android 10–16, although the app supports Android 10 (API 29) and up. | Low | All mobile stories | Mobile | — |
| KI-26 | Only unit tests for the logic; there are no automated UI tests. Screens were tested by hand. | Low | All mobile stories | Mobile | — |
| KI-27 | The loan note card was tested with a loan note added by hand in the emulator, not with a real mint (`seed_emulator.py --chain`). | Low | US-133 | Mobile | — |
| KI-28 | Borrower chat was tested with the seeded thread and messages added in the emulator UI, not end to end with portal replies (US-255). The broker is shown as "Your broker", not by name. | Low | US-141 | Mobile | — |
| KI-29 | After a support request or review the borrower sees the reference or thank-you, but the app has no list of their past requests or reviews. | Low | US-161, US-162 | Mobile | Staff see them in Firestore |
| — | Web portal: to be filled by the Web lead before the final submission. | | | Web | |
>>>>>>> origin/develop
