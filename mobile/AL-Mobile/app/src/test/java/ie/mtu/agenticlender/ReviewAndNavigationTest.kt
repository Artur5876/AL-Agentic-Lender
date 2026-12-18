package ie.mtu.agenticlender

import ie.mtu.agenticlender.navigation.BOTTOM_TABS
import ie.mtu.agenticlender.navigation.Routes
import ie.mtu.agenticlender.navigation.screenTitle
import ie.mtu.agenticlender.navigation.showsBackArrow
import ie.mtu.agenticlender.navigation.showsBars
import ie.mtu.agenticlender.review.MAX_COMMENT_LENGTH
import ie.mtu.agenticlender.review.ratingLabel
import ie.mtu.agenticlender.review.validateReview
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

// Unit tests for AL-13 US-162 Rate and review the service, and the new top/bottom bars
class ReviewAndNavigationTest {

    // ---------- AL-13 review ----------

    @Test
    fun ratingOneToFive_withNoComment_isValid() {
        assertEquals("", validateReview(1, ""))
        assertEquals("", validateReview(5, ""))
    }

    @Test
    fun noStarPicked_isAnError() {
        assertEquals("Please pick a rating from 1 to 5 stars.", validateReview(0, "Great"))
    }

    @Test
    fun ratingAboveFive_isAnError() {
        assertTrue(validateReview(6, "").isNotEmpty())
    }

    @Test
    fun tooLongComment_isAnError() {
        val longText = "a".repeat(MAX_COMMENT_LENGTH + 1)
        assertTrue(validateReview(4, longText).isNotEmpty())
    }

    @Test
    fun ratings_haveAWord() {
        assertEquals("Very poor", ratingLabel(1))
        assertEquals("Excellent", ratingLabel(5))
        assertEquals("Tap a star to rate", ratingLabel(0))
    }

    // ---------- navigation bars ----------

    @Test
    fun bottomBar_hasFourTabs_inOrder() {
        assertEquals(
            listOf("Home", "My application", "Estimate", "Help"),
            BOTTOM_TABS.map { it.label }
        )
    }

    @Test
    fun barsAreHidden_onLoginAndRegister() {
        assertFalse(showsBars(Routes.LOGIN))
        assertFalse(showsBars(Routes.REGISTER))
        assertTrue(showsBars(Routes.PROPERTY_CHECKER))
    }

    @Test
    fun backArrow_onlyOnScreensThatAreNotTabs() {
        assertFalse(showsBackArrow(Routes.PROPERTY_CHECKER))
        assertFalse(showsBackArrow(Routes.MY_APPLICATION))
        assertTrue(showsBackArrow(Routes.LOAN_APPLICATION))
        assertTrue(showsBackArrow(Routes.REVIEW))
    }

    @Test
    fun everyScreen_hasATitle() {
        assertEquals("Property Checker", screenTitle(Routes.PROPERTY_CHECKER))
        assertEquals("Rate our service", screenTitle(Routes.REVIEW))
    }
}