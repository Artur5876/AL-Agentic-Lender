package ie.mtu.agenticlender.support

import com.google.firebase.auth.FirebaseAuth
import com.google.firebase.firestore.FieldValue
import com.google.firebase.firestore.FirebaseFirestore
import com.google.firebase.firestore.Query
import kotlinx.coroutines.tasks.await

// AL-12 US-161: saves a support request in Firestore (supportRequests collection).
// The fields match docs/data-model.md and firebase/firestore.rules.

// Saves the request and returns its reference number (the document ID).
// Throws an exception if it fails, so the screen can show an error.
suspend fun submitSupportRequest(category: String, description: String): String {
    val uid = FirebaseAuth.getInstance().currentUser?.uid
        ?: throw Exception("You're not logged in. Please log in again.")

    val db = FirebaseFirestore.getInstance()

    // If the borrower has an application, link the request to it so staff can find it.
    // It's optional, so if it can't be found the request is still sent without it.
    val applicationId = findLatestApplicationId(uid)

    // The data to save. createdAt uses the server's time (the rules require this).
    val request = mutableMapOf<String, Any>(
        "borrowerId" to uid,
        "category" to category,
        "description" to description.trim(),
        "status" to "open",
        "createdAt" to FieldValue.serverTimestamp()
    )
    if (applicationId != null) {
        request["applicationId"] = applicationId
    }

    // document() with no name makes a new document with a random ID.
    // We take the ID first, because that ID is the reference number we show the borrower.
    val newDocument = db.collection("supportRequests").document()
    newDocument.set(request).await() // wait until Firestore has saved it

    return newDocument.id
}

// Finds the ID of the borrower's latest application, or null if they don't have one.
// Same query as the "My application" screen.
private suspend fun findLatestApplicationId(uid: String): String? {
    return try {
        val result = FirebaseFirestore.getInstance()
            .collection("applications")
            .whereEqualTo("borrowerId", uid)
            .orderBy("createdAt", Query.Direction.DESCENDING)
            .limit(1)
            .get()
            .await()
        result.documents.firstOrNull()?.id
    } catch (e: Exception) {
        null // not important enough to stop the request
    }
}