package ie.mtu.agenticlender

import ie.mtu.agenticlender.application.aprDifferenceText
import ie.mtu.agenticlender.application.formatApr
import ie.mtu.agenticlender.application.greenExplanation
import ie.mtu.agenticlender.application.greenHeadline
import ie.mtu.agenticlender.application.greenIncentiveFromMap
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

// Unit tests for AL-53 US-502 Show green-incentive eligibility and APR difference
class GreenIncentiveTest {

    // greenIncentive maps the way the backend saves them (docs/api.md, US-501)
    private val qualifyingMap = mapOf(
        "qualifies" to true, "ber" to "B2", "discountBps" to 25L, "baseAprBps" to 390L, "aprBps" to 365L
    )
    private val notQualifyingMap = mapOf(
        "qualifies" to false, "ber" to "C1", "discountBps" to 0L, "baseAprBps" to 390L, "aprBps" to 390L
    )

    @Test
    fun noGreenIncentive_meansNoCard() {
        assertNull(greenIncentiveFromMap(null))
    }

    @Test
    fun qualifyingHome_readsAllTheFields() {
        val incentive = greenIncentiveFromMap(qualifyingMap)!!
        assertTrue(incentive.qualifies)
        assertEquals("B2", incentive.ber)
        assertEquals(25, incentive.discountBps)
        assertEquals(390, incentive.baseAprBps)
        assertEquals(365, incentive.aprBps)
    }

    @Test
    fun qualifyingHome_showsTheDiscount() {
        val incentive = greenIncentiveFromMap(qualifyingMap)!!
        assertEquals("Green Mortgage: you qualify", greenHeadline(incentive))
        assertEquals("3.90%", formatApr(incentive.baseAprBps))
        assertEquals("3.65%", formatApr(incentive.aprBps))
        assertEquals("−0.25%", aprDifferenceText(incentive))
        assertTrue(greenExplanation(incentive).contains("B2"))
    }

    @Test
    fun notQualifyingHome_showsNoChange() {
        val incentive = greenIncentiveFromMap(notQualifyingMap)!!
        assertFalse(incentive.qualifies)
        assertEquals("Green Mortgage: not eligible", greenHeadline(incentive))
        assertEquals("No change", aprDifferenceText(incentive))
        assertTrue(greenExplanation(incentive).contains("B3 or better"))
    }
}