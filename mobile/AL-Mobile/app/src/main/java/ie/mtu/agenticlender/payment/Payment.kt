package ie.mtu.agenticlender.payment

import java.util.Locale

// AL-11 US-151 Pay an appraisal / verification fee (sandbox).
// Plain Kotlin only (no Android, Firebase or Stripe), so it can be unit tested on its own.

// The fee is set by the backend (€95.00). This is only used for the button text before paying.
const val FEE_CENTS = 9500

// Cents as euro, e.g. 9500 -> "€95.00"
fun formatCents(cents: Int): String {
    return String.format(Locale.UK, "€%,.2f", cents / 100.0)
}

// The pay button only shows if the fee isn't paid yet
// and the application isn't declined or closed (the backend refuses those).
fun canPayFee(status: String, isPaid: Boolean): Boolean {
    return !isPaid && status != "declined" && status != "closed"
}

// Turns the backend's error code (docs/api.md, "Fast-track appraisal fee") into a message for the borrower
fun paymentErrorMessage(code: String): String {
    return when (code) {
        "already_paid" -> "This fee has already been paid."
        "payment_not_allowed" -> "This application can't take a payment (it's declined or closed)."
        "payment_not_confirmed" -> "We haven't received your payment yet. We'll check again next time you open this screen."
        "payment_provider_unavailable" -> "The payment service isn't available right now. Please try again in a minute."
        "payments_not_configured" -> "Payments aren't set up on the server yet."
        "network" -> "Couldn't reach the server. Check your connection and try again."
        else -> "Something went wrong with the payment. Please try again."
    }
}

// Errors where it's worth keeping the payment and trying "confirm" again later
fun shouldRetryConfirm(code: String): Boolean {
    return code == "payment_not_confirmed" || code == "payment_provider_unavailable" || code == "network"
}