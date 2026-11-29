package ie.mtu.agenticlender.messages

import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

// AL-10 US-141 Message my assigned broker or lending officer.
// Plain Kotlin only (no Android or Firebase), so it can be unit tested on its own.

// The longest message allowed (same limit as firebase/firestore.rules)
const val MAX_MESSAGE_LENGTH = 2000

// One message in the thread (applications/{id}/messages in Firestore)
data class ChatMessage(
    val id: String,          // Firestore document ID
    val senderId: String,    // UID of whoever sent it
    val senderRole: String,  // "borrower", "broker" or "underwriter"
    val text: String,
    val sentAt: Date?        // when it was sent
)

// Who sent it, as shown above the message bubble
fun senderLabel(message: ChatMessage, myUid: String?): String {
    if (message.senderId == myUid) return "You"
    return when (message.senderRole) {
        "broker" -> "Your broker"
        "underwriter" -> "Lending officer"
        "borrower" -> "Borrower"
        else -> "Staff"
    }
}

// True if the message was sent by the signed-in borrower (shown on the right)
fun isMine(message: ChatMessage, myUid: String?): Boolean {
    return myUid != null && message.senderId == myUid
}

// Checks a message before sending it.
// Returns an error message to show, or "" if everything is fine.
fun validateMessage(text: String): String {
    return when {
        text.isBlank() -> "Please type a message."
        text.trim().length > MAX_MESSAGE_LENGTH ->
            "Please keep your message under $MAX_MESSAGE_LENGTH characters."
        else -> ""
    }
}

// The time under a message, e.g. "29 Nov, 17:15". Empty if there's no time yet.
fun formatMessageTime(date: Date?): String {
    if (date == null) return ""
    return SimpleDateFormat("d MMM, HH:mm", Locale.UK).format(date)
}