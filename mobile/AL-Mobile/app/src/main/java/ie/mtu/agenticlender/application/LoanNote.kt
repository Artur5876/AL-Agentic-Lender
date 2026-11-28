package ie.mtu.agenticlender.application

import java.util.Locale

// AL-9 US-133 See my digital loan note once minted.
// Plain Kotlin only (no Android or Firebase), so it can be unit tested on its own.

// The APR the backend uses when it mints a loan note (backend/app/config.py default_apr_bps).
// 390 basis points = 3.90 %. Only used if the loan note in Firestore doesn't have its own "aprBps".
const val DEFAULT_APR_BPS = 390

// Everything the loan note card shows
data class LoanNote(
    val tokenId: Long?,       // the loan note's number on the blockchain, e.g. 1
    val txHash: String,       // the mint transaction, e.g. "0x3f2a..."
    val chainStatus: String,  // "minted", "funded" or "closed"
    val principal: Double?,   // the loan amount in euro
    val aprBps: Int,          // APR in basis points (390 = 3.90 %)
    val termYears: Int?       // length of the loan in years
)

// Builds a LoanNote from two maps in the application document:
// - loanNote:   {tokenId, txHash, auditHash, auditTxHash, chainStatus} (set by the backend on approval)
// - financials: {loanAmount, termYears, ...} (what the borrower entered)
// Returns null if there's no loan note yet (the application isn't approved).
fun loanNoteFromMaps(loanNote: Map<*, *>?, financials: Map<*, *>?): LoanNote? {
    if (loanNote == null) return null

    return LoanNote(
        // Firestore numbers can come back as Long or Double, so read them as Number first
        tokenId = (loanNote["tokenId"] as? Number)?.toLong(),
        txHash = loanNote["txHash"] as? String ?: "",
        chainStatus = loanNote["chainStatus"] as? String ?: "",
        // The note's principal on-chain is loanAmount x 100 (cents), so loanAmount is the same value in euro
        principal = (financials?.get("loanAmount") as? Number)?.toDouble(),
        aprBps = (loanNote["aprBps"] as? Number)?.toInt() ?: DEFAULT_APR_BPS,
        termYears = (financials?.get("termYears") as? Number)?.toInt()
    )
}

// Turns the on-chain status code into a name: Minted / Funded / Closed
fun chainStatusLabel(code: String): String {
    return when (code) {
        "minted" -> "Minted"
        "funded" -> "Funded"
        "closed" -> "Closed"
        "" -> "Unknown"
        else -> code // anything new is shown as it is
    }
}

// Token ID with a # in front, e.g. "#1"
fun formatTokenId(tokenId: Long?): String {
    return if (tokenId == null) "—" else "#$tokenId"
}

// Euro amount with commas and no cents, e.g. "€335,000"
fun formatEuro(amount: Double?): String {
    return if (amount == null) "—" else String.format(Locale.UK, "€%,.0f", amount)
}

// APR from basis points, e.g. 390 -> "3.90%"
fun formatApr(aprBps: Int): String {
    return String.format(Locale.UK, "%.2f%%", aprBps / 100.0)
}

// Loan term, e.g. "30 years"
fun formatTerm(termYears: Int?): String {
    return if (termYears == null) "—" else "$termYears years"
}