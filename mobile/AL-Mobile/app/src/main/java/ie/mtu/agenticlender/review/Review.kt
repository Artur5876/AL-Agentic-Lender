package ie.mtu.agenticlender.review

// AL-13 US-162 Rate and review the service.
// Plain Kotlin only (no Android or Firebase), so it can be unit tested on its own.

// The longest comment allowed (same limit as firebase/firestore.rules)
const val MAX_COMMENT_LENGTH = 1000

// A word for each star rating, shown under the stars
fun ratingLabel(rating: Int): String {
    return when (rating) {
        1 -> "Very poor"
        2 -> "Poor"
        3 -> "OK"
        4 -> "Good"
        5 -> "Excellent"
        else -> "Tap a star to rate"
    }
}

// Checks the form before sending it.
// Returns an error message to show, or "" if everything is fine.
fun validateReview(rating: Int, comment: String): String {
    return when {
        rating !in 1..5 -> "Please pick a rating from 1 to 5 stars."
        comment.trim().length > MAX_COMMENT_LENGTH ->
            "Please keep your comment under $MAX_COMMENT_LENGTH characters."
        else -> ""
    }
}