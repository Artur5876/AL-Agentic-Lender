package ie.mtu.agenticlender.application

// AL-53 US-502 Show green-incentive eligibility and APR difference.
// The backend (US-501) saves a "greenIncentive" map on every new application:
//   {qualifies, ber, discountBps, baseAprBps, aprBps}
// BER A1 to B3 qualifies for 25 basis points (0.25%) off the APR.
// Plain Kotlin only (no Android or Firebase), so it can be unit tested on its own.

data class GreenIncentive(
    val qualifies: Boolean, // true if the BER is B3 or better
    val ber: String,        // the property's BER, e.g. "B2"
    val discountBps: Int,   // 25 if it qualifies, 0 if not
    val baseAprBps: Int,    // standard APR, e.g. 390 = 3.90%
    val aprBps: Int         // APR after the discount, e.g. 365 = 3.65%
)

// Builds a GreenIncentive from the Firestore map.
// Returns null if the application doesn't have one (applications made before US-501).
fun greenIncentiveFromMap(map: Map<*, *>?): GreenIncentive? {
    if (map == null) return null

    val baseAprBps = (map["baseAprBps"] as? Number)?.toInt() ?: DEFAULT_APR_BPS
    return GreenIncentive(
        qualifies = map["qualifies"] as? Boolean ?: false,
        ber = map["ber"] as? String ?: "",
        discountBps = (map["discountBps"] as? Number)?.toInt() ?: 0,
        baseAprBps = baseAprBps,
        aprBps = (map["aprBps"] as? Number)?.toInt() ?: baseAprBps
    )
}

// The heading on the card
fun greenHeadline(incentive: GreenIncentive): String {
    return if (incentive.qualifies) "Green Mortgage: you qualify" else "Green Mortgage: not eligible"
}

// One line explaining why, e.g. "Your home's BER is B2 (B3 or better), so you get 0.25% off your APR."
fun greenExplanation(incentive: GreenIncentive): String {
    val ber = incentive.ber.ifEmpty { "unknown" }
    return if (incentive.qualifies) {
        "Your home's BER is $ber (B3 or better), so you get ${formatBps(incentive.discountBps)} off your APR."
    } else {
        "Your home's BER is $ber. Homes rated B3 or better get 0.25% off the APR."
    }
}

// The APR difference, e.g. 25 -> "−0.25%", 0 -> "No change"
fun aprDifferenceText(incentive: GreenIncentive): String {
    return if (incentive.discountBps > 0) "−${formatBps(incentive.discountBps)}" else "No change"
}

// Basis points as a percentage, e.g. 25 -> "0.25%"
fun formatBps(bps: Int): String = formatApr(bps) // same maths as the APR: 25 / 100 = 0.25%