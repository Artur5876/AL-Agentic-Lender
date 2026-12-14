# Final report: review of objectives and future enhancements

Group 11, AL: Agentic Lender. Drafted 14 Dec 2026 for the final submission. Sources: Jira project AL
(59 stories, all Done on 14 Dec 2026), `docs/known-issues.md` and the supervisor feedback of 8 Dec 2026.
AI details are in `docs/final-report-ai.md`.

Each owner should check their rows before the report is submitted.

## 1. Review of objectives

**Legend:** *Achieved* means it works to specification. *Partly* means it works, with a limitation
listed in the known issues. *Not achieved* means the objective was not met.

### Overall

| Objective from the brief | Result |
|---|---|
| Borrower mobile app: apply, get a valuation, follow the application, see the loan note | **Achieved** (13 stories, US-101 to US-162) |
| Staff web portal for brokers and underwriters, with role-based access | **Achieved** (14 stories, US-201 to US-255) |
| Multi-agent AI committee that recommends a decision | **Achieved**: four agents, three LLM providers. **Partly**: no failover when a provider is down (KI-01) |
| Use CrewAI, AutoGen or LangGraph | **Not achieved by choice.** Plain Python orchestration, justified in `final-report-ai.md` §2 |
| Valuation model trained on a real dataset with floor area and BER | **Achieved** after feedback: Daft.ie 2024 listings (was synthetic). Asking prices, not sale prices (KI-04) |
| Loan notes as ERC-721 tokens, with the audit hash on-chain | **Achieved** on a local chain (Anvil); not deployed to a public testnet |
| Audit check that detects changes after approval | **Achieved** after feedback: audit record v2 covers borrower, financials and property (US-332) |
| Green Mortgage Smart Incentive | **Achieved**: BER A1–B3 gets 25 bps off the APR, applied by the contract (US-501, US-502) |
| Payments in sandbox | **Partly**: Stripe test mode works; no webhook (KI-19) |
| Shared repository, CI, no secrets in Git, one-command start | **Achieved** (US-601 to US-603, US-341) |
| Tested main scenario and known-issues list | **Achieved** (US-605, US-607). The end-to-end test is run by hand, not in CI (KI-08) |

### By area

| Area (owner) | Achieved | Partly or not achieved |
|---|---|---|
| **Mobile** (Eoin) | All 13 borrower stories plus US-502. Passwords hidden and server address moved out of the code after feedback (KI-32, KI-33) | Each machine must set `server.ip` (KI-33). Tested on one emulator only (KI-34). No UI tests (KI-35). Loan note card and chat not tested end to end with a real mint or portal replies (KI-36, KI-37). No history of past support requests or reviews (KI-38) |
| **Web portal** (Ronel) | All 14 staff stories. Test results recorded for the stress test, audit pack and message replies after feedback | No standalone audit-check screen (KI-22). No automated web tests (KI-24). Message replies have no unread indicator or paging (KI-25). The audit pack shows the approver's user ID and is a plain-text PDF (KI-26). Approve has no automatic retry if minting fails (KI-31) |
| **Core: API, data, chain** (Artur) | All 18 Core and DevOps stories. After feedback: audit record v2 (US-332), claim before minting so parallel approvals mint once (KI-12), seed valuations from the model (US-604) | Base APR mismatch: 4.00% in the calculation module vs 3.90% on the loan note (KI-09). Chain and Firestore can disagree after a partial failure, repaired by hand (KI-10, KI-11). Nothing sets `funded` automatically (KI-17). Token revocation not checked (KI-18). Risk tier not set automatically (KI-28) |
| **AI** (Taras) | All 11 AI stories plus US-605 and US-607. After feedback: real Daft.ie dataset (US-401, US-402) | No provider failover (KI-01, KI-02). A failed committee is not re-run (KI-03). Approval likelihood is a fixed rule (KI-06). The local valuation agent is slow on CPU (KI-07). No agent framework, by choice |

## 2. Future enhancements

### Reliability

- **LLM provider failover** and a retry queue, so a failed committee run is retried, not left as
  "Pending" (KI-01, KI-02, KI-03).
- **Repair chain/Firestore mismatches automatically**, for example a job that reads `LoanMinted`
  events and fills in missing Firestore updates (KI-10, KI-11).
- **Stripe webhook**, so a payment is recorded even if the app closes mid-payment (KI-19), and
  automatic refunds for duplicate payments (KI-20).
- **Automatic retry of a failed mint** in the portal (KI-31).

### AI and data

- **Train on sale prices**: join PPR sales with BER and floor area (by address or Eircode), instead of
  asking prices (KI-04).
- **Location features** (latitude and longitude, distance to city centres) to cut valuation error
  inside large counties.
- **A calibrated approval likelihood and risk tier**, learned from real lending outcomes (KI-06,
  KI-28).
- **LangGraph orchestration** when the committee flow becomes dynamic: asking the borrower for
  missing documents, re-running one agent, or escalating to a human.

### Product

- **Public testnet deployment** of the loan-note contract, and a standalone audit-check screen
  (KI-22).
- **Notifications and unread indicators** for messages in the app and portal (KI-25), and a history
  of support requests and reviews (KI-38).
- **Automatic status changes**, for example `funded` when the loan is paid out (KI-17).
- **Resolve the base APR** to one configured value (KI-09).

### Quality

- **Automated UI tests** for the web portal and mobile app (KI-24, KI-35), and tests on real phones
  and older Android versions (KI-34).
- **Run the end-to-end test in CI** with a stub committee (KI-08).
- **Check revoked Firebase tokens** on each request (KI-18).
