package ie.mtu.agenticlender.review

import com.google.firebase.auth.FirebaseAuth
import com.google.firebase.firestore.FieldValue
import com.google.firebase.firestore.FirebaseFirestore
import kotlinx.coroutines.tasks.await

// AL-13 US-162: saves a review in Firestore (reviews collection).
// The fields match docs/data-model.md and firebase/firestore.rules.

// Saves the review. Throws an exception if it fails, so the screen can show an error.
suspend fun submitReview(rating: Int, comment: String) {
    val uid = FirebaseAuth.getInstance().currentUser?.uid
        ?: throw Exception("You're not logged in. Please log in again.")

    // The data to save. createdAt uses the server's time (the rules require this).
    val review = mutableMapOf<String, Any>(
        "borrowerId" to uid,
        "rating" to rating,
        "createdAt" to FieldValue.serverTimestamp()
    )

    // The comment is optional, so it's only added if the borrower wrote something
    if (comment.isNotBlank()) {
        review["comment"] = comment.trim()
    }

    // add() makes a new document with a random ID, and await() waits until it's saved
    FirebaseFirestore.getInstance()
        .collection("reviews")
        .add(review)
        .await()
}