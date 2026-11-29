# Contracts (Solidity / Hardhat)

Owner: Core lead. Loan note ERC-721 (US-321), minter role (US-322), audit hash (US-331),
green discount (US-501).
Hardhat 2.29 (runs on Node 20+), Solidity 0.8.28, OpenZeppelin Contracts 5.6.
The local chain runs as the `anvil` service in `docker-compose.yml` (chainId 31337).

## `LoanNote` (contracts/LoanNote.sol)

ERC-721 + AccessControl. One token per approved loan, minted to the bank's own address.

| Per token | Type | Notes |
|---|---|---|
| `principalCents` | uint256 | Loan amount in euro cents (no decimals on-chain) |
| `aprBps` | uint16 | **Final** APR in basis points, after any green discount (`365` = 3.65 %) |
| `termYears` | uint8 | |
| `status` | enum | `0 Minted`, `1 Funded`, `2 Closed`. Set by `setStatus`, forward only (US-323) |
| `borrowerRef` | bytes32 | **Pseudonymous**: SHA-256 of `borrowerId + secret salt`, computed by the backend |
| `baseAprBps` | uint16 | Rate before the green discount (`390`) — US-501 |
| `berIndex` | uint8 | Property BER: position in A1 A2 A3 B1 B2 B3 C1 C2 C3 D1 D2 E1 E2 F G (0–14) — US-501 |

**No personal data on-chain.** No names, emails or addresses. The salt stays in the backend's
git-ignored `.env`, so `borrowerRef` cannot be linked to a borrower from the chain alone.

| Function | Who | What |
|---|---|---|
| `mint(to, principalCents, baseAprBps, termYears, borrowerRef, berIndex) → tokenId` | `MINTER_ROLE` | Token IDs start at 1. **US-501:** if `berIndex <= GREEN_MAX_BER_INDEX` (5 = B3) the stored `aprBps = baseAprBps - GREEN_DISCOUNT_BPS` (25) and `GreenDiscountApplied(tokenId, baseAprBps, aprBps)` is emitted. Always emits `LoanMinted` (its `aprBps` = final rate). Reverts `InvalidLoanTerms` for zero principal, zero term, empty `borrowerRef`, `berIndex > 14`, or a discount that would take the APR to 0 or below |
| `getLoan(tokenId) → Loan` | anyone | Reverts `ERC721NonexistentToken` for unknown IDs |
| `grantRole(MINTER_ROLE, account)` / `revokeRole` | `DEFAULT_ADMIN_ROLE` | Admin = the deployer |
| `recordAudit(tokenId, auditHash)` | `MINTER_ROLE` | US-331. Token must exist, hash non-zero, **write-once** (second call reverts `AuditAlreadyRecorded`). Emits `AuditRecorded` |
| `setStatus(tokenId, to)` | `MINTER_ROLE` | US-323. Forward only: `Minted → Funded → Closed`. Skipping, going back or repeating reverts `InvalidStatusChange(tokenId, from, to)`. Emits `LoanStatusChanged(tokenId, from, to)`. The backend calls it when the application moves to `funded` / `closed` |
| `getAuditHash(tokenId) → bytes32` | anyone | `0x00…0` until recorded. Reverts `ERC721NonexistentToken` for unknown IDs |

The two green constants are public and must equal `backend/app/green.py`
(`backend/tests/test_green.py` reads them from this file and fails if they differ).

**ABI changed in Sprint 3 (US-501 new `mint` signature, US-323 `setStatus`).** Redeploy after pulling:
`npm run deploy:local` (or `docker compose up --build`, which redeploys automatically).
A backend running against an old `deployments/local.json` will fail every approval with `mint_failed`.

A call to `mint` from an account without `MINTER_ROLE` reverts with
`AccessControlUnauthorizedAccount(account, MINTER_ROLE)`, and that includes the admin.

## Commands

```bash
cd contracts
npm ci                 # first time
npx hardhat test       # unit tests on the in-process Hardhat network (no node needed)
```

## Deploy to the local chain

With the whole stack (`docker compose up --build`, US-341) this happens automatically: the
one-shot `deploy` service (`contracts/Dockerfile`) waits for anvil, runs `scripts/deploy.js`, and
exits. To deploy by hand instead (e.g. anvil only, or after restarting it):

```bash
docker compose up anvil          # RPC on http://127.0.0.1:8545
cd contracts && npm run deploy:local
```

The script refuses any chain whose ID is not 31337. It writes **`deployments/local.json`**:

```json
{ "contract": "LoanNote", "network": "anvil", "chainId": 31337, "address": "0x…",
  "deployer": "0x…", "minter": "0x…", "blockNumber": 1, "deployedAt": "…", "abi": [ … ] }
```

The backend (`backend/app/chain.py`) reads the address and ABI from this file. It is **git-ignored**
because every fresh anvil chain gives a new address, so run the deploy again after restarting anvil.

Optional environment variables (put them in your shell or a git-ignored `.env`, never in code):

| Variable | Default | Meaning |
|---|---|---|
| `AL_CHAIN_RPC_URL` | `http://127.0.0.1:8545` | Chain RPC |
| `AL_CHAIN_DEPLOYER_KEY` | none: the node's first unlocked dev account | Deployer private key |
| `AL_CHAIN_MINTER_ADDRESS` | the deployer | Account that gets `MINTER_ROLE` (the backend signer) |

## Audit hash (US-331)

`auditHash` is the SHA-256 of the decision record serialised by `backend/app/audit.py`
(`canonical_json`: sorted keys, no spaces, UTF-8, datetimes as ISO 8601 UTC). Anyone with the
Firestore record can recompute it and compare with `getAuditHash(tokenId)`: a single changed
field gives a different hash. The record itself (memo, metrics) stays off-chain.
