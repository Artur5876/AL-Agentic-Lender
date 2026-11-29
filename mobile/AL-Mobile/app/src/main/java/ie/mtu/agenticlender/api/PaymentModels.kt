package ie.mtu.agenticlender.api

// AL-11 US-151: what the fee endpoints send back (docs/api.md, "Fast-track appraisal fee")

// POST /applications/{id}/payments -> 201. Nothing is saved yet.
data class PaymentStartResponse(
    val paymentId: String,
    val clientSecret: String,    // given to Stripe's PaymentSheet
    val publishableKey: String,  // Stripe test key, also for PaymentSheet
    val amount: Int,             // in cents, e.g. 9500 = €95.00
    val currency: String         // "eur"
)

// POST /applications/{id}/payments/{paymentId}/confirm -> 200 once Stripe says it's paid
data class PaymentConfirmResponse(
    val paymentId: String,
    val applicationId: String,
    val borrowerId: String,
    val amount: Int,
    val currency: String,
    val stripePaymentIntentId: String,
    val status: String,          // "succeeded"
    val createdAt: String?
)