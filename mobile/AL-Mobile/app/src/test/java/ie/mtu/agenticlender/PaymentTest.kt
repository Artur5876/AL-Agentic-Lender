package ie.mtu.agenticlender

import ie.mtu.agenticlender.payment.FEE_CENTS
import ie.mtu.agenticlender.payment.canPayFee
import ie.mtu.agenticlender.payment.formatCents
import ie.mtu.agenticlender.payment.paymentErrorMessage
import ie.mtu.agenticlender.payment.shouldRetryConfirm
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

// Unit tests for AL-11 US-151 Pay an appraisal / verification fee (sandbox)
class PaymentTest {

    @Test
    fun fee_isShownInEuro() {
        assertEquals("€95.00", formatCents(FEE_CENTS))
        assertEquals("€1,250.50", formatCents(125050))
    }

    @Test
    fun payButton_showsOnlyWhenTheFeeCanBePaid() {
        assertTrue(canPayFee("applied", isPaid = false))
        assertFalse(canPayFee("applied", isPaid = true))   // already paid
        assertFalse(canPayFee("declined", isPaid = false)) // backend refuses
        assertFalse(canPayFee("closed", isPaid = false))   // backend refuses
    }

    @Test
    fun errorCodes_haveFriendlyMessages() {
        assertEquals("This fee has already been paid.", paymentErrorMessage("already_paid"))
        assertTrue(paymentErrorMessage("payments_not_configured").contains("aren't set up"))
        assertTrue(paymentErrorMessage("something_new").contains("try again"))
    }

    @Test
    fun onlyTemporaryErrors_areRetried() {
        assertTrue(shouldRetryConfirm("payment_not_confirmed"))
        assertTrue(shouldRetryConfirm("payment_provider_unavailable"))
        assertFalse(shouldRetryConfirm("already_paid"))
        assertFalse(shouldRetryConfirm("payment_not_allowed"))
    }
}