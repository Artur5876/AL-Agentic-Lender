package ie.mtu.agenticlender.api

import okhttp3.ResponseBody
import retrofit2.Response
import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.Header
import retrofit2.http.POST
import retrofit2.http.Path

interface ApiService {

    @GET("health")
    suspend fun health(): Response<ResponseBody>

    @POST("valuations")
    suspend fun createValuation(
        @Header("Authorization") auth: String,
        @Body request: ValuationRequest
    ): Response<ValuationResponse>

    // AL-3 US-111: borrowing estimate from the calculation module (nothing is saved)
    @POST("affordability")
    suspend fun getAffordability(
        @Header("Authorization") auth: String,
        @Body request: AffordabilityRequest
    ): Response<AffordabilityResponse>

    @POST("applications")
    suspend fun submitApplication(
        @Header("Authorization") auth: String,
        @Body request: ApplicationRequest
    ): Response<ApplicationResponse>

    // AL-11 US-151: start paying the appraisal fee (no body). Nothing is saved yet.
    @POST("applications/{id}/payments")
    suspend fun startPayment(
        @Header("Authorization") auth: String,
        @Path("id") applicationId: String
    ): Response<PaymentStartResponse>

    // AL-11 US-151: after Stripe's PaymentSheet completes, the backend checks with Stripe and saves it.
    // Safe to call again (e.g. if the app closed before it finished).
    @POST("applications/{id}/payments/{paymentId}/confirm")
    suspend fun confirmPayment(
        @Header("Authorization") auth: String,
        @Path("id") applicationId: String,
        @Path("paymentId") paymentId: String
    ): Response<PaymentConfirmResponse>
}