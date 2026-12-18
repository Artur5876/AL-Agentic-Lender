# Web portal test results: stress test, audit pack, message replies (Ronel)

Tested by hand on the local Docker stack (`develop`, 5 and 13-14 Dec 2026). Demo logins: `rachel@example.com` (underwriter), `ciaran@example.com` (broker), password `al-demo-pass`.

## Stress test (US-241, AL-23)

| ID | What I did | Should happen | What happened | Result | Screenshot |
|---|---|---|---|---|---|
| TC-241-01 | Signed in as rachel, opened "Rate shock simulator", clicked +200 bps | Five open applications simulated. Aoife Byrne (AL-2026-0117) goes from €1,599.34 to €2,008.49 a month and 24.0% to 29.2% DTI | Same figures. Footer says the figures come from `POST /stress-test`. Emma Nolan (funded) is included | Pass | [Simulator at +200 bps](test-screenshots/web/TC-241-01-simulator-200bps.png) |
| TC-241-02 | Signed in as ciaran (broker), opened `/simulator` | "Only underwriters can run the stress test" | Same message, no table | Pass | [Broker message](test-screenshots/web/TC-241-02-broker-blocked.png) |
| TC-241-03 | Created a high-DTI application (income 70,000, loan 280,000, debts 900), opened the simulator, clicked +100 bps | The application is under the 40% limit now and over it at +100 bps: breach count 1, "Newly over" row in red | Application AL-2026-0122 went from 38.3% to 41.2% DTI at +100 bps. Tiles: 6 simulated, 0 over now, 1 over at +100 bps, +1 newly over. The chart shows 1 from +100 bps and the row says "Newly over" in red | Pass | [Breach at +100 bps](test-screenshots/web/TC-241-03-simulator-breach-100bps.png) |
| TC-241-04 | Compared the application's data in the Firestore emulator before and after using the simulator | No document changes | Before and after running the simulator (Run again, +100/+200/+300 bps), AL-2026-0122 still has `status: ai_deliberated`, `updatedAt` 13 Dec 21:24:08 and the same `statusHistory`. Nothing was written | Pass | [Before](test-screenshots/web/TC-241-04-firestore-before.png), [After](test-screenshots/web/TC-241-04-firestore-after.png), [Run again](test-screenshots/web/TC-241-04-simulator-run-again.png) |

## Audit pack (US-253, AL-26)

| ID | What I did | Should happen | What happened | Result | Screenshot |
|---|---|---|---|---|---|
| TC-253-01 | Approved AL-2026-0117, waited for "Minting loan note…", clicked Download PDF | PDF with decision, approver, date, credit memo, valuation, LTV, DTI, token ID and hashes | All fields present. Token #1, chain status minted | Pass | [Audit pack PDF](test-screenshots/web/TC-253-01-audit-pack-approved.pdf) |
| TC-253-02 | Read the "On-chain record" section of the PDF | On-chain, recomputed and stored hash identical, "Hash matches on-chain: Yes" | All three hashes `9c37eb59…7529346`, match Yes, checked 5 Dec 15:11 UTC. The card on the page showed the green badge | Pass | [Green badge](test-screenshots/web/TC-253-02-green-badge-on-card.png) |
| TC-253-03 | Declined a seeded application with a reason, downloaded the PDF and CSV | Pack shows the reason and "No on-chain record" | Same. Hash and transaction fields "Not recorded" | Pass | Not attached |
| TC-253-04 | Downloaded a pack before the `audit-check` endpoint was merged | Pack still downloads and says "Not verified" | Downloaded, "Not verified" in the pack, amber badge on the card | Pass | Not attached |
| TC-253-05 | Downloaded the CSV for the approved application | Same fields as the PDF, € and accents readable in Excel | CSV for AL-2026-0117 opens in Excel with Section, Field and Value columns. Token #1, chain status minted, on-chain, recomputed and stored hashes all `65d58f43…c1382`, match Yes. (AL-2026-0115, approved in the seed data, shows "Not recorded" because it has no minted loan note) | Pass | [CSV in Excel](test-screenshots/web/TC-253-05-csv-in-excel.png), [Seeded app, no on-chain record](test-screenshots/web/TC-253-05-csv-seeded-no-onchain-record.png) |
| TC-253-06 | Changed `metrics.ltv` in the Firestore emulator for the approved application, downloaded the pack again | "Hash matches on-chain: NO" (the record changed after approval). Restore the value to get "Yes" again | Changed `metrics.ltv` from 0.8596 to 0.9596. Pack shows LTV 96.0%, recomputed hash `74d14db6…` differs from on-chain `65d58f43…`, "Hash matches on-chain: NO, the record has changed since approval or differs from the chain" (14 Dec 12:46 UTC). After restoring 0.8596 the pack shows all three hashes identical and "Yes" (12:47 UTC) | Pass | [Original ltv](test-screenshots/web/TC-253-06-ltv-original-value.png), [Pack, NO](test-screenshots/web/TC-253-06-pack-hash-no-match.png), [Pack after restore](test-screenshots/web/TC-253-06-pack-after-restore.png) |

## Message replies (US-255, AL-27)

| ID | What I did | Should happen | What happened | Result | Screenshot |
|---|---|---|---|---|---|
| TC-255-01 | Opened Aoife's loan file as rachel | "Messages with the borrower" shows the thread, oldest first. Aoife's message under her name, staff as "Broker" | Same | Pass | [Thread as rachel](test-screenshots/web/TC-255-01-thread-as-rachel.png) |
| TC-255-02 | Opened the same file as ciaran | His own messages on the right as "You" | Same | Pass | [Thread as ciaran](test-screenshots/web/TC-255-02-thread-as-ciaran.png) |
| TC-255-03 | Typed a reply and clicked Send reply | Reply appears on the right at once, box clears, counter back to 0/2000 | Same, timestamped 15:21 | Pass | [Reply sent](test-screenshots/web/TC-255-03-reply-sent.png) |
| TC-255-04 | Left the reply box empty | Send reply is disabled | Button greyed out | Pass | [Send disabled](test-screenshots/web/TC-255-04-send-disabled-when-empty.png) |
| TC-255-05 | Opened Aoife's chat on AL-2026-0117 in the mobile app (Eoin), sent a reply as rachel from the loan file | Reply shows in the app without a refresh | "Test test" sent at 12:29 on 18 Dec appeared in the app straight away on the left as "Lending officer", no refresh. Aoife's answer from the app then showed in the portal | Pass | [App before](test-screenshots/web/TC-255-05-app-before-reply.png), [Sent from portal](test-screenshots/web/TC-255-05-reply-sent-from-portal.png), [Reply in app](test-screenshots/web/TC-255-05-reply-in-app.png), [Answer in portal](test-screenshots/web/TC-255-05-portal-after-app-reply.png) |

## Known limits

Tested by hand only: the web portal has no automated tests (`docs/known-issues.md`, KI-24). The agent verdict comparison (US-232) was tested with hand-set verdicts.