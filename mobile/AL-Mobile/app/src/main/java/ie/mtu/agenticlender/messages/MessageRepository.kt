package ie.mtu.agenticlender.messages

import com.google.firebase.auth.FirebaseAuth
import com.google.firebase.firestore.DocumentSnapshot
import com.google.firebase.firestore.FieldValue
import com.google.firebase.firestore.FirebaseFirestore
import com.google.firebase.firestore.ListenerRegistration
import com.google.firebase.firestore.Query
import kotlinx.coroutines.tasks.await

// AL-10 US-141: reads and sends messages in an application's thread,
// applications/{applicationId}/messages (docs/data-model.md).
// The security rules make sure only the borrower, the assigned broker and underwriters can use it.

// The UID of whoever is signed in (null if nobody is)
fun currentUid(): String? = FirebaseAuth.getInstance().currentUser?.uid

// Starts listening to the thread. onChange is called straight away with every message,
// then again whenever a new message arrives (real time, no refresh needed).
// Returns the listener, so the screen can stop it (registration.remove()) when it closes.
fun listenToMessages(
    applicationId: String,
    onChange: (List<ChatMessage>) -> Unit,
    onError: (String) -> Unit
): ListenerRegistration {
    return FirebaseFirestore.getInstance()
        .collection("applications")
        .document(applicationId)
        .collection("messages")
        .orderBy("sentAt", Query.Direction.ASCENDING) // oldest at the top, newest at the bottom
        .addSnapshotListener { snapshot, error ->
            if (error != null) {
                onError("Couldn't load your messages: ${error.message}")
                return@addSnapshotListener
            }
            val messages = snapshot?.documents.orEmpty().map { toChatMessage(it) }
            onChange(messages)
        }
}

// Sends a message. Throws an exception if it fails, so the screen can show an error.
suspend fun sendMessage(applicationId: String, text: String) {
    val uid = currentUid() ?: throw Exception("You're not logged in. Please log in again.")

    // Exactly the four fields the rules allow. sentAt uses the server's time (the rules require this).
    val message = mapOf(
        "senderId" to uid,
        "senderRole" to "borrower", // the mobile app is only for borrowers
        "text" to text.trim(),
        "sentAt" to FieldValue.serverTimestamp()
    )

    FirebaseFirestore.getInstance()
        .collection("applications")
        .document(applicationId)
        .collection("messages")
        .add(message)
        .await() // wait until Firestore has saved it
}

// Turns a Firestore document into a ChatMessage
private fun toChatMessage(document: DocumentSnapshot): ChatMessage {
    return ChatMessage(
        id = document.id,
        senderId = document.getString("senderId") ?: "",
        senderRole = document.getString("senderRole") ?: "",
        text = document.getString("text") ?: "",
        // ESTIMATE: a message we've just sent shows the phone's time
        // until the server's time comes back, instead of no time at all
        sentAt = document.getTimestamp(
            "sentAt",
            DocumentSnapshot.ServerTimestampBehavior.ESTIMATE
        )?.toDate()
    )
}