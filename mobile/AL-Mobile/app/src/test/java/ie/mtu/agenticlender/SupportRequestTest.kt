package ie.mtu.agenticlender

import ie.mtu.agenticlender.support.MAX_DESCRIPTION_LENGTH
import ie.mtu.agenticlender.support.SUPPORT_CATEGORIES
import ie.mtu.agenticlender.support.acknowledgementText
import ie.mtu.agenticlender.support.categoryLabel
import ie.mtu.agenticlender.support.validateSupportRequest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

// Unit tests for AL-12 US-161 Submit a support request
class SupportRequestTest {

    @Test
    fun categories_matchTheFirestoreRules() {
        // firebase/firestore.rules only allows these four codes
        assertEquals(
            setOf("my_application", "payment", "account", "other"),
            SUPPORT_CATEGORIES.keys
        )
    }

    @Test
    fun categoryCodes_haveReadableNames() {
        assertEquals("Payment", categoryLabel("payment"))
        assertEquals("My application", categoryLabel("my_application"))
    }

    @Test
    fun validRequest_hasNoError() {
        assertEquals("", validateSupportRequest("payment", "I was charged twice."))
    }

    @Test
    fun missingCategory_isAnError() {
        assertEquals("Please pick a category.", validateSupportRequest("", "Help please"))
    }

    @Test
    fun emptyDescription_isAnError() {
        assertEquals(
            "Please describe what you need help with.",
            validateSupportRequest("account", "   ")
        )
    }

    @Test
    fun tooLongDescription_isAnError() {
        val longText = "a".repeat(MAX_DESCRIPTION_LENGTH + 1)
        assertTrue(validateSupportRequest("other", longText).isNotEmpty())
    }

    @Test
    fun acknowledgement_includesTheReference() {
        assertTrue(acknowledgementText("abc123XYZ").contains("abc123XYZ"))
    }
}