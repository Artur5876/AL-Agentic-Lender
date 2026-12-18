package ie.mtu.agenticlender

import ie.mtu.agenticlender.messages.ChatMessage
import ie.mtu.agenticlender.messages.MAX_MESSAGE_LENGTH
import ie.mtu.agenticlender.messages.formatMessageTime
import ie.mtu.agenticlender.messages.isMine
import ie.mtu.agenticlender.messages.senderLabel
import ie.mtu.agenticlender.messages.validateMessage
import ie.mtu.agenticlender.navigation.Routes
import ie.mtu.agenticlender.navigation.messagesRoute
import ie.mtu.agenticlender.navigation.screenTitle
import ie.mtu.agenticlender.navigation.showsBackArrow
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.util.Calendar

// Unit tests for AL-10 US-141 Message my assigned broker or lending officer
class MessageTest {

    // A message the way it's stored in Firestore
    private fun message(senderId: String, role: String) =
        ChatMessage(id = "m1", senderId = senderId, senderRole = role, text = "Hi", sentAt = null)

    @Test
    fun myOwnMessage_saysYou_andIsMine() {
        val mine = message("borrower-aoife", "borrower")
        assertEquals("You", senderLabel(mine, "borrower-aoife"))
        assertTrue(isMine(mine, "borrower-aoife"))
    }

    @Test
    fun staffMessages_showTheirRole() {
        assertEquals("Your broker", senderLabel(message("broker-ciaran", "broker"), "borrower-aoife"))
        assertEquals("Lending officer", senderLabel(message("uw-rachel", "underwriter"), "borrower-aoife"))
        assertFalse(isMine(message("broker-ciaran", "broker"), "borrower-aoife"))
    }

    @Test
    fun emptyMessage_isAnError() {
        assertEquals("Please type a message.", validateMessage("   "))
    }

    @Test
    fun tooLongMessage_isAnError() {
        assertTrue(validateMessage("a".repeat(MAX_MESSAGE_LENGTH + 1)).isNotEmpty())
    }

    @Test
    fun normalMessage_isFine() {
        assertEquals("", validateMessage("How long does the review take?"))
    }

    @Test
    fun time_isFormattedForTheScreen() {
        val calendar = Calendar.getInstance()
        calendar.set(2026, Calendar.NOVEMBER, 29, 17, 15)
        assertEquals("29 Nov, 17:15", formatMessageTime(calendar.time))
        assertEquals("", formatMessageTime(null))
    }

    @Test
    fun messagesScreen_hasTitleAndBackArrow() {
        assertEquals("messages/AL-2026-0117", messagesRoute("AL-2026-0117"))
        assertEquals("Messages", screenTitle(Routes.MESSAGES))
        assertTrue(showsBackArrow(Routes.MESSAGES))
    }
}