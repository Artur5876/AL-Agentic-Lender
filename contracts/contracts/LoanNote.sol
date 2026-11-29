// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {AccessControl} from "@openzeppelin/contracts/access/AccessControl.sol";
import {ERC721} from "@openzeppelin/contracts/token/ERC721/ERC721.sol";

/// @title AL loan note (US-321, US-322) with audit hash (US-331), green discount (US-501)
///        and on-chain status (US-323)
/// @notice One NFT per approved loan. Stores only loan terms and a PSEUDONYMOUS borrower
///         reference (bytes32 = SHA-256 of borrowerId + secret salt, computed off-chain).
///         No names, emails, addresses or other personal data are ever stored on-chain.
/// @dev Only accounts with MINTER_ROLE (the AL backend's signer) can mint.
///      recordAudit stores the SHA-256 of the canonical decision record (backend/app/audit.py)
///      once per token, so any later change to the off-chain record can be detected.
///      US-501: mint takes the BASE rate and the property's BER; the contract applies the
///      Green Mortgage discount itself, so the rate on the note is enforced on-chain.
///      Academic prototype on a local chain; not a real financial instrument.
contract LoanNote is ERC721, AccessControl {
    bytes32 public constant MINTER_ROLE = keccak256("MINTER_ROLE");

    /// US-501 Green Mortgage Smart Incentive. backend/app/green.py must use the same values
    /// (backend/tests/test_green.py reads them from this file and fails if they differ).
    /// berIndex = position in A1 A2 A3 B1 B2 B3 C1 C2 C3 D1 D2 E1 E2 F G (0-14).
    uint16 public constant GREEN_DISCOUNT_BPS = 25;
    uint8 public constant GREEN_MAX_BER_INDEX = 5; // B3 or better qualifies
    uint8 public constant MAX_BER_INDEX = 14; // G

    /// Lifecycle of the note on-chain. Forward only: Minted -> Funded -> Closed (US-323).
    enum LoanStatus {
        Minted,
        Funded,
        Closed
    }

    struct Loan {
        uint256 principalCents; // loan amount in euro cents (integers only on-chain)
        uint16 aprBps; // FINAL annual rate in basis points (after any green discount)
        uint8 termYears;
        LoanStatus status;
        bytes32 borrowerRef; // pseudonymous, see contract notice
        uint16 baseAprBps; // rate before the green discount, 390 = 3.90%
        uint8 berIndex; // 0 = A1 ... 14 = G
    }

    event LoanMinted(
        uint256 indexed tokenId,
        address indexed to,
        bytes32 indexed borrowerRef,
        uint256 principalCents,
        uint16 aprBps,
        uint8 termYears
    );

    event AuditRecorded(uint256 indexed tokenId, bytes32 auditHash);

    event LoanStatusChanged(uint256 indexed tokenId, LoanStatus from, LoanStatus to);

    /// Emitted only when the BER qualifies; aprBps = baseAprBps - GREEN_DISCOUNT_BPS.
    event GreenDiscountApplied(uint256 indexed tokenId, uint16 baseAprBps, uint16 aprBps);

    error InvalidLoanTerms();
    error EmptyAuditHash();
    error AuditAlreadyRecorded(uint256 tokenId);
    error InvalidStatusChange(uint256 tokenId, LoanStatus from, LoanStatus to);

    uint256 private _nextTokenId = 1;
    mapping(uint256 tokenId => Loan) private _loans;
    mapping(uint256 tokenId => bytes32) private _auditHashes;

    /// @param admin gets DEFAULT_ADMIN_ROLE and can grant or revoke MINTER_ROLE.
    constructor(address admin) ERC721("AL Loan Note", "ALLN") {
        _grantRole(DEFAULT_ADMIN_ROLE, admin);
    }

    /// @notice Mint a loan note to `to` (the bank's own address in AL).
    /// @param baseAprBps rate before the green discount; the stored aprBps is the final rate.
    /// @param berIndex the property's BER as 0 (A1) ... 14 (G); <= 5 (B3) gets the discount.
    /// @return tokenId the new token's ID (starts at 1, increases by 1).
    function mint(
        address to,
        uint256 principalCents,
        uint16 baseAprBps,
        uint8 termYears,
        bytes32 borrowerRef,
        uint8 berIndex
    ) external onlyRole(MINTER_ROLE) returns (uint256 tokenId) {
        if (principalCents == 0 || termYears == 0 || borrowerRef == bytes32(0)
            || berIndex > MAX_BER_INDEX) {
            revert InvalidLoanTerms();
        }
        bool green = berIndex <= GREEN_MAX_BER_INDEX;
        if (green && baseAprBps <= GREEN_DISCOUNT_BPS) revert InvalidLoanTerms();
        uint16 aprBps = green ? baseAprBps - GREEN_DISCOUNT_BPS : baseAprBps;

        tokenId = _nextTokenId++;
        _loans[tokenId] = Loan(principalCents, aprBps, termYears, LoanStatus.Minted, borrowerRef,
                               baseAprBps, berIndex);
        _safeMint(to, tokenId);
        emit LoanMinted(tokenId, to, borrowerRef, principalCents, aprBps, termYears);
        if (green) emit GreenDiscountApplied(tokenId, baseAprBps, aprBps);
    }

    /// @notice Read a loan note. Reverts with ERC721NonexistentToken for unknown IDs.
    function getLoan(uint256 tokenId) external view returns (Loan memory) {
        _requireOwned(tokenId);
        return _loans[tokenId];
    }

    /// @notice Move the note one step forward: Minted -> Funded -> Closed (US-323).
    ///         Anything else (skipping, going back, repeating) reverts InvalidStatusChange.
    function setStatus(uint256 tokenId, LoanStatus to) external onlyRole(MINTER_ROLE) {
        _requireOwned(tokenId);
        LoanStatus from = _loans[tokenId].status;
        if (uint8(to) != uint8(from) + 1) revert InvalidStatusChange(tokenId, from, to);
        _loans[tokenId].status = to;
        emit LoanStatusChanged(tokenId, from, to);
    }

    /// @notice Store the audit hash of a loan's decision record. Write-once per token.
    function recordAudit(uint256 tokenId, bytes32 auditHash) external onlyRole(MINTER_ROLE) {
        _requireOwned(tokenId);
        if (auditHash == bytes32(0)) revert EmptyAuditHash();
        if (_auditHashes[tokenId] != bytes32(0)) revert AuditAlreadyRecorded(tokenId);
        _auditHashes[tokenId] = auditHash;
        emit AuditRecorded(tokenId, auditHash);
    }

    /// @notice The stored audit hash, or bytes32(0) if none recorded yet.
    ///         Reverts with ERC721NonexistentToken for unknown IDs.
    function getAuditHash(uint256 tokenId) external view returns (bytes32) {
        _requireOwned(tokenId);
        return _auditHashes[tokenId];
    }

    function supportsInterface(bytes4 interfaceId)
        public
        view
        override(ERC721, AccessControl)
        returns (bool)
    {
        return super.supportsInterface(interfaceId);
    }
}
