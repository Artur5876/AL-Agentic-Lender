"""Green Mortgage Smart Incentive (US-501).

Rule (agreed 28 Nov 2026): a property with BER B3 or better (A1 ... B3) gets 25 basis points
off the base APR. The LoanNote contract applies the discount at mint; this module mirrors the
same rule so the backend can store the preview at submission (application.greenIncentive,
shown by US-502) and tell the contract which BER the property has.

GREEN_DISCOUNT_BPS and GREEN_MAX_BER_INDEX must equal the constants in
contracts/contracts/LoanNote.sol: backend/tests/test_green.py fails if they differ.
Only the rate changes; LTI/LTV/DTI/repayment metrics are not recomputed with it.
"""

from __future__ import annotations

from typing import get_args

from .models import Ber

BER_ORDER: tuple[str, ...] = get_args(Ber)  # A1 A2 A3 B1 B2 B3 C1 ... F G, best first
GREEN_DISCOUNT_BPS = 25
GREEN_MAX_BER_INDEX = BER_ORDER.index("B3")  # 5


def ber_index(ber: str) -> int:
    """Position of the BER in BER_ORDER (0 = A1 ... 14 = G), as the contract expects."""
    try:
        return BER_ORDER.index(ber)
    except ValueError:
        raise ValueError(f"Unknown BER rating {ber!r}.") from None


def green_incentive(ber: str, base_apr_bps: int) -> dict:
    """{qualifies, ber, discountBps, baseAprBps, aprBps}, stored as application.greenIncentive."""
    qualifies = ber_index(ber) <= GREEN_MAX_BER_INDEX
    discount = GREEN_DISCOUNT_BPS if qualifies else 0
    if base_apr_bps - discount <= 0:
        raise ValueError("The green discount would take the APR to 0 or below.")
    return {"qualifies": qualifies, "ber": ber, "discountBps": discount,
            "baseAprBps": base_apr_bps, "aprBps": base_apr_bps - discount}
