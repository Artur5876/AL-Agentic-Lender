package ie.mtu.agenticlender

import ie.mtu.agenticlender.application.DEFAULT_APR_BPS
import ie.mtu.agenticlender.application.chainStatusLabel
import ie.mtu.agenticlender.application.formatApr
import ie.mtu.agenticlender.application.formatEuro
import ie.mtu.agenticlender.application.formatTerm
import ie.mtu.agenticlender.application.formatTokenId
import ie.mtu.agenticlender.application.loanNoteFromMaps
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

// Unit tests for AL-9 US-133 See my digital loan note once minted
class LoanNoteTest {

    // A loan note the way the backend saves it (docs/api.md), plus the borrower's financials
    private val loanNoteMap = mapOf(
        "tokenId" to 1L,
        "txHash" to "0xabc123",
        "auditHash" to "3f2a",
        "auditTxHash" to "0xdef456",
        "chainStatus" to "minted"
    )
    private val financialsMap = mapOf("loanAmount" to 335000L, "termYears" to 30L)

    @Test
    fun noLoanNote_meansNothingToShow() {
        assertNull(loanNoteFromMaps(null, financialsMap))
    }

    @Test
    fun loanNote_readsAllTheFields() {
        val note = loanNoteFromMaps(loanNoteMap, financialsMap)!!
        assertEquals(1L, note.tokenId)
        assertEquals("0xabc123", note.txHash)
        assertEquals("minted", note.chainStatus)
        assertEquals(335000.0, note.principal!!, 0.001)
        assertEquals(30, note.termYears)
    }

    @Test
    fun missingApr_usesTheBackendDefault() {
        val note = loanNoteFromMaps(loanNoteMap, financialsMap)!!
        assertEquals(DEFAULT_APR_BPS, note.aprBps)
    }

    @Test
    fun aprOnTheLoanNote_isUsedWhenItIsThere() {
        val note = loanNoteFromMaps(loanNoteMap + ("aprBps" to 425L), financialsMap)!!
        assertEquals(425, note.aprBps)
    }

    @Test
    fun chainStatus_hasReadableNames() {
        assertEquals("Minted", chainStatusLabel("minted"))
        assertEquals("Funded", chainStatusLabel("funded"))
        assertEquals("Closed", chainStatusLabel("closed"))
        assertEquals("Unknown", chainStatusLabel(""))
    }

    @Test
    fun values_areFormattedForTheScreen() {
        assertEquals("#1", formatTokenId(1L))
        assertEquals("€335,000", formatEuro(335000.0))
        assertEquals("3.90%", formatApr(390))
        assertEquals("30 years", formatTerm(30))
        assertEquals("—", formatEuro(null))
    }
}