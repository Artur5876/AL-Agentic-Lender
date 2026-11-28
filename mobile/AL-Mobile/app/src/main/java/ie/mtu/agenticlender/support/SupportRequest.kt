package ie.mtu.agenticlender.support

// AL-12 US-161 Submit a support request.
// Plain Kotlin only (no Android or Firebase), so it can be unit tested on its own.

// The longest description allowed (same limit as firebase/firestore.rules)
const val MAX_DESCRIPTION_LENGTH = 2000

// The categories the borrower can pick: code saved in Firestore -> name shown on screen.
// The codes must match the list in firebase/firestore.rules, or Firestore will refuse the request.
val SUPPORT_CATEGORIES = mapOf(
    "my_application" to "My application",
    "payment" to "Payment",
    "account" to "My account",
    "other" to "Something else"
)

// Turns a category code into its name, e.g. "payment" -> "Payment"
fun categoryLabel(code: String): String = SUPPORT_CATEGORIES[code] ?: code

// Checks the form before sending it.
// Returns an error message to show, or "" if everything is fine.
fun validateSupportRequest(category: String, description: String): String {
    return when {
        category !in SUPPORT_CATEGORIES -> "Please pick a category."
        description.isBlank() -> "Please describe what you need help with."
        description.trim().length > MAX_DESCRIPTION_LENGTH ->
            "Please keep the description under $MAX_DESCRIPTION_LENGTH characters."
        else -> ""
    }
}

// The automatic acknowledgement shown once the request is saved.
// The reference is the Firestore document ID (docs/data-model.md).
fun acknowledgementText(reference: String): String {
    return "Thanks, we've received your request. Your reference number is $reference. " +
            "Our team will get back to you as soon as possible."
}