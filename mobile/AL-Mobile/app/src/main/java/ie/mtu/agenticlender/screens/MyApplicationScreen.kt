package ie.mtu.agenticlender.screens

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import com.stripe.android.PaymentConfiguration
import com.stripe.android.paymentsheet.PaymentSheet
import com.stripe.android.paymentsheet.PaymentSheetResult
import com.stripe.android.paymentsheet.rememberPaymentSheet
import ie.mtu.agenticlender.api.PaymentStartResponse
import ie.mtu.agenticlender.payment.FEE_CENTS
import ie.mtu.agenticlender.payment.PaymentCallResult
import ie.mtu.agenticlender.payment.PaymentRepository
import ie.mtu.agenticlender.payment.PendingPayment
import ie.mtu.agenticlender.payment.canPayFee
import ie.mtu.agenticlender.payment.formatCents
import ie.mtu.agenticlender.payment.shouldRetryConfirm
import kotlinx.coroutines.launch
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import ie.mtu.agenticlender.application.DTI_EXPLANATION
import ie.mtu.agenticlender.application.LTV_EXPLANATION
import ie.mtu.agenticlender.application.BorrowerApplication
import ie.mtu.agenticlender.application.GreenIncentive
import ie.mtu.agenticlender.application.LoanNote
import ie.mtu.agenticlender.application.aprDifferenceText
import ie.mtu.agenticlender.application.greenExplanation
import ie.mtu.agenticlender.application.greenHeadline
import ie.mtu.agenticlender.application.PENDING_TEXT
import ie.mtu.agenticlender.application.chainStatusLabel
import ie.mtu.agenticlender.application.checkText
import ie.mtu.agenticlender.application.formatApr
import ie.mtu.agenticlender.application.formatEuro
import ie.mtu.agenticlender.application.formatPercent
import ie.mtu.agenticlender.application.formatTerm
import ie.mtu.agenticlender.application.formatTime
import ie.mtu.agenticlender.application.formatTokenId
import ie.mtu.agenticlender.application.isPending
import ie.mtu.agenticlender.application.LIKELIHOOD_FALLBACK_NOTE
import ie.mtu.agenticlender.application.likelihoodText
import ie.mtu.agenticlender.application.listenToLatestApplication
import ie.mtu.agenticlender.application.nextStepText
import ie.mtu.agenticlender.application.statusLabel
import ie.mtu.agenticlender.application.upcomingStatuses

// "My application" screen:
// - AL-8 US-132: the application's lifecycle state, with a timeline and timestamps, updating live
// - AL-7 US-131: LTV and DTI with a one-line explanation each, "Pending" until the AI committee is done
// - AL-9 US-133: the digital loan note, shown once it has been minted
// - AL-10 US-141: a button to message the broker or lending officer about this application
// - AL-53 US-502: whether the home qualifies for the Green Mortgage, and the APR difference
// - AL-11 US-151: pay the €95 fast-track appraisal fee with Stripe (test mode)
// The title is in the app's top bar (navigation/AppNavigation.kt), so it isn't repeated here.
@Composable
fun MyApplicationScreen(
    // AL-10 US-141: opens the chat for an application. Empty by default so old calls still work.
    onMessageBroker: (String) -> Unit = {}
) {
    var application by remember { mutableStateOf<BorrowerApplication?>(null) }
    var loading by remember { mutableStateOf(true) }
    var errorMessage by remember { mutableStateOf("") }

    // Start the live Firestore listener when the screen opens, and stop it when the screen closes
    DisposableEffect(Unit) {
        val registration = listenToLatestApplication(
            onChange = { latest ->
                application = latest
                loading = false
                errorMessage = ""
            },
            onError = { message ->
                errorMessage = message
                loading = false
            }
        )
        onDispose { registration?.remove() }
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(16.dp)
    ) {
        // A local copy, so Kotlin knows it can't change while we use it
        val current = application

        when {
            loading -> CircularProgressIndicator()
            errorMessage.isNotEmpty() -> Text(errorMessage, color = MaterialTheme.colorScheme.error)
            current == null -> Text("You haven't submitted an application yet.")
            else -> ApplicationDetails(current, onMessageBroker)
        }
    }
}

// Everything shown once the application has loaded
@Composable
private fun ApplicationDetails(application: BorrowerApplication, onMessageBroker: (String) -> Unit) {
    // Current status and what happens next
    Card(modifier = Modifier.fillMaxWidth()) {
        Column(modifier = Modifier.padding(16.dp)) {
            Text("Reference: ${application.reference}")
            Text(
                text = statusLabel(application.status),
                style = MaterialTheme.typography.titleLarge,
                fontWeight = FontWeight.Bold
            )
            Spacer(modifier = Modifier.height(4.dp))
            Text(nextStepText(application.status))
            Spacer(modifier = Modifier.height(12.dp))

            // AL-10 US-141: chat with the broker or lending officer about this application
            OutlinedButton(
                onClick = { onMessageBroker(application.reference) },
                modifier = Modifier.fillMaxWidth()
            ) {
                Text("Message my broker")
            }
        }
    }

    // AL-11: the appraisal fee card (pay button, or "paid")
    Spacer(modifier = Modifier.height(16.dp))
    AppraisalFeeCard(application)

    // AL-53: the Green Mortgage card (not shown for old applications that don't have it)
    val greenIncentive = application.greenIncentive
    if (greenIncentive != null) {
        Spacer(modifier = Modifier.height(16.dp))
        GreenIncentiveCard(greenIncentive)
    }

    // AL-9: the loan note card only appears once the loan note has been minted
    val loanNote = application.loanNote
    if (loanNote != null) {
        Spacer(modifier = Modifier.height(16.dp))
        LoanNoteCard(loanNote)
    }

    Spacer(modifier = Modifier.height(16.dp))
    Timeline(application)

    Spacer(modifier = Modifier.height(16.dp))
    MetricsCard(application)
}

// AL-11 US-151: the fast-track appraisal fee.
// Pay -> backend starts a payment -> Stripe's PaymentSheet -> backend confirms -> "paid".
// We only say "paid" after confirm comes back OK (or Firestore shows payment.status = "paid").
@Composable
private fun AppraisalFeeCard(application: BorrowerApplication) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val repository = remember { PaymentRepository() }

    var busy by remember { mutableStateOf(false) }
    var message by remember { mutableStateOf("") }
    var paidHere by remember { mutableStateOf(false) }          // confirm came back OK on this screen
    var currentPaymentId by remember { mutableStateOf<String?>(null) }

    val applicationId = application.reference
    val isPaid = application.feePaid || paidHere

    // Step 3: ask the backend to confirm with Stripe. quiet = don't show "not paid yet" on screen open.
    fun confirm(paymentId: String, quiet: Boolean) {
        scope.launch {
            busy = true
            when (val result = repository.confirm(applicationId, paymentId)) {
                is PaymentCallResult.Success -> {
                    PendingPayment.clear(context, applicationId)
                    paidHere = true
                    message = "Thanks! Your ${formatCents(result.data.amount)} payment was received."
                }
                is PaymentCallResult.Failure -> {
                    if (result.code == "already_paid") {
                        PendingPayment.clear(context, applicationId)
                        paidHere = true
                        message = ""
                    } else if (shouldRetryConfirm(result.code)) {
                        // Keep it saved, so we try again next time the screen opens
                        if (!quiet) message = result.message
                    } else {
                        PendingPayment.clear(context, applicationId)
                        message = result.message
                    }
                }
            }
            busy = false
        }
    }

    // Stripe's payment screen. This runs when the borrower finishes, cancels, or it fails.
    val paymentSheet = rememberPaymentSheet { result ->
        when (result) {
            is PaymentSheetResult.Completed -> currentPaymentId?.let { confirm(it, quiet = false) }
            is PaymentSheetResult.Canceled -> {
                PendingPayment.clear(context, applicationId) // nothing was paid
                message = "Payment cancelled."
                busy = false
            }
            is PaymentSheetResult.Failed -> {
                message = "Payment failed: ${result.error.message}"
                busy = false
            }
        }
    }

    // If the app closed mid-way last time, confirm that payment again when the screen opens
    LaunchedEffect(applicationId, application.feePaid) {
        val pending = PendingPayment.get(context, applicationId)
        if (!application.feePaid && pending != null) {
            confirm(pending, quiet = true)
        }
    }

    // Steps 1 and 2: start the payment on the backend, then open Stripe's PaymentSheet
    fun startPayment() {
        scope.launch {
            busy = true
            message = ""
            when (val result = repository.start(applicationId)) {
                is PaymentCallResult.Success -> {
                    val start: PaymentStartResponse = result.data
                    PaymentConfiguration.init(context, start.publishableKey) // Stripe test key from the backend
                    currentPaymentId = start.paymentId
                    PendingPayment.save(context, applicationId, start.paymentId)
                    paymentSheet.presentWithPaymentIntent(
                        start.clientSecret,
                        PaymentSheet.Configuration("Agentic Lender")
                    )
                    // busy stays true until the PaymentSheet result comes back
                }
                is PaymentCallResult.Failure -> {
                    message = result.message
                    busy = false
                }
            }
        }
    }

    Card(modifier = Modifier.fillMaxWidth()) {
        Column(modifier = Modifier.padding(16.dp)) {
            Text("Fast-track appraisal", style = MaterialTheme.typography.titleMedium)
            Spacer(modifier = Modifier.height(4.dp))

            when {
                isPaid -> Text(
                    "✓ Appraisal fee paid",
                    fontWeight = FontWeight.Bold,
                    color = MaterialTheme.colorScheme.primary
                )
                canPayFee(application.status, isPaid) -> {
                    Text(
                        "Pay the ${formatCents(FEE_CENTS)} appraisal and verification fee to speed up your application.",
                        style = MaterialTheme.typography.bodySmall
                    )
                    Spacer(modifier = Modifier.height(8.dp))
                    Button(
                        onClick = { startPayment() },
                        enabled = !busy, // stops double taps while it's working
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        if (busy) {
                            CircularProgressIndicator(modifier = Modifier.size(20.dp))
                        } else {
                            Text("Pay ${formatCents(FEE_CENTS)}")
                        }
                    }
                    Text(
                        "Test mode: no real money is taken.",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
                else -> Text(
                    "The appraisal fee isn't available for this application.",
                    style = MaterialTheme.typography.bodySmall
                )
            }

            if (message.isNotEmpty()) {
                Spacer(modifier = Modifier.height(8.dp))
                Text(message, style = MaterialTheme.typography.bodySmall)
            }
        }
    }
}

// AL-53 US-502: Green Mortgage eligibility and the APR difference
@Composable
private fun GreenIncentiveCard(incentive: GreenIncentive) {
    // Green-tinted card when the home qualifies, the normal card colour when it doesn't
    val cardColours = if (incentive.qualifies) {
        CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.tertiaryContainer)
    } else {
        CardDefaults.cardColors()
    }

    Card(modifier = Modifier.fillMaxWidth(), colors = cardColours) {
        Column(modifier = Modifier.padding(16.dp)) {
            Text(
                text = (if (incentive.qualifies) "🌱 " else "") + greenHeadline(incentive),
                style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.Bold
            )
            Spacer(modifier = Modifier.height(4.dp))
            Text(greenExplanation(incentive), style = MaterialTheme.typography.bodySmall)
            Spacer(modifier = Modifier.height(8.dp))

            Text("Standard APR: ${formatApr(incentive.baseAprBps)}")
            Text("Your APR: ${formatApr(incentive.aprBps)}", fontWeight = FontWeight.Bold)
            Text("Difference: ${aprDifferenceText(incentive)}")

            Spacer(modifier = Modifier.height(4.dp))
            Text(
                "This is a preview. The final rate is set when your loan note is minted.",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }
    }
}

// AL-9 US-133: token ID, transaction hash, principal, APR, term and on-chain status
@Composable
private fun LoanNoteCard(loanNote: LoanNote) {
    Card(modifier = Modifier.fillMaxWidth()) {
        Column(modifier = Modifier.padding(16.dp)) {
            Text("Your digital loan note", style = MaterialTheme.typography.titleMedium)
            Text(
                "Your loan is recorded on the blockchain.",
                style = MaterialTheme.typography.bodySmall
            )
            Spacer(modifier = Modifier.height(8.dp))

            Text(
                "On-chain status: ${chainStatusLabel(loanNote.chainStatus)}",
                fontWeight = FontWeight.Bold,
                color = MaterialTheme.colorScheme.primary
            )
            Spacer(modifier = Modifier.height(8.dp))

            Text("Token ID: ${formatTokenId(loanNote.tokenId)}")
            Text("Principal: ${formatEuro(loanNote.principal)}")
            Text("APR: ${formatApr(loanNote.aprBps)}")
            Text("Term: ${formatTerm(loanNote.termYears)}")
            Spacer(modifier = Modifier.height(8.dp))

            // The hash is long, so it's in small text. SelectionContainer lets the borrower copy it.
            Text("Transaction hash:")
            SelectionContainer {
                Text(
                    text = loanNote.txHash.ifEmpty { "—" },
                    style = MaterialTheme.typography.bodySmall
                )
            }
        }
    }
}

// AL-8: every status reached so far (with time and reason), then the ones still to come
@Composable
private fun Timeline(application: BorrowerApplication) {
    Text("Progress", style = MaterialTheme.typography.titleMedium)
    Spacer(modifier = Modifier.height(8.dp))

    // Steps already reached: filled dot
    application.timeline.forEach { step ->
        Row(modifier = Modifier.padding(vertical = 4.dp)) {
            Text("●  ")
            Column {
                Text(step.label, fontWeight = FontWeight.Bold)
                val time = formatTime(step.at)
                if (time.isNotEmpty()) Text(time, style = MaterialTheme.typography.bodySmall)
                if (!step.reason.isNullOrBlank()) Text("Reason: ${step.reason}")
            }
        }
    }

    // Steps still to come: empty dot, greyed out
    upcomingStatuses(application.status).forEach { code ->
        Row(modifier = Modifier.padding(vertical = 4.dp)) {
            Text("○  ", color = MaterialTheme.colorScheme.onSurfaceVariant)
            Text(
                text = "${statusLabel(code)} (not yet)",
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }
    }
}

// AL-7: LTV and DTI from the stored metrics, or "Pending"; AL-44: approval likelihood under them
@Composable
private fun MetricsCard(application: BorrowerApplication) {
    Card(modifier = Modifier.fillMaxWidth()) {
        Column(modifier = Modifier.padding(16.dp)) {
            Text("Your numbers", style = MaterialTheme.typography.titleMedium)
            Spacer(modifier = Modifier.height(8.dp))

            val metrics = application.metrics
            when {
                isPending(application.status) -> Text(PENDING_TEXT)
                metrics == null -> Text("Your numbers aren't available for this application.")
                else -> {
                    MetricRow("LTV", formatPercent(metrics.ltv), checkText(metrics.ltvOk), metrics.ltvOk, LTV_EXPLANATION)
                    Spacer(modifier = Modifier.height(12.dp))
                    MetricRow("DTI", formatPercent(metrics.dti), checkText(metrics.dtiOk), metrics.dtiOk, DTI_EXPLANATION)
                }
            }

            // AL-44 US-405: indicative approval likelihood from the calculation module.
            // Applications from before US-405 have none, so nothing is shown for them.
            val likelihood = metrics?.likelihood
            if (!isPending(application.status) && likelihood != null) {
                Spacer(modifier = Modifier.height(12.dp))
                // Red for "low", the app's main colour otherwise
                val colour = if (likelihood.band == "low") MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.primary
                Text("Approval likelihood: ${likelihoodText(likelihood)}", fontWeight = FontWeight.Bold, color = colour)
                likelihood.reasons.forEach { reason ->
                    Text("• $reason", style = MaterialTheme.typography.bodySmall)
                }
                Text(
                    likelihood.note ?: LIKELIHOOD_FALLBACK_NOTE,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
        }
    }
}

// One number: name and value, the pass/fail check, and the explanation underneath
@Composable
private fun MetricRow(name: String, value: String, check: String, ok: Boolean?, explanation: String) {
    Text("$name: $value", fontWeight = FontWeight.Bold)
    if (check.isNotEmpty()) {
        // Red when above the limit, the app's main colour when within it
        val colour = if (ok == false) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.primary
        Text(check, color = colour)
    }
    Text(explanation, style = MaterialTheme.typography.bodySmall)
}