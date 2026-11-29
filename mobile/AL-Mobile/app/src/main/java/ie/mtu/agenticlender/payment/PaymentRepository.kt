package ie.mtu.agenticlender.payment

import android.content.Context
import com.google.firebase.auth.FirebaseAuth
import com.google.gson.Gson
import com.google.gson.JsonParseException
import ie.mtu.agenticlender.api.ApiErrorResponse
import ie.mtu.agenticlender.api.ApiService
import ie.mtu.agenticlender.api.PaymentConfirmResponse
import ie.mtu.agenticlender.api.PaymentStartResponse
import ie.mtu.agenticlender.api.RetrofitClient
import kotlinx.coroutines.tasks.await
import retrofit2.Response
import java.io.IOException

// AL-11 US-151: talks to the backend's fee endpoints.
// 1. start()   -> POST /applications/{id}/payments            (gets Stripe's clientSecret)
// 2. the app shows Stripe's PaymentSheet
// 3. confirm() -> POST /applications/{id}/payments/{paymentId}/confirm (backend checks with Stripe and saves it)

// The answer from either call: it worked (with the data), or it failed (with an error code)
sealed interface PaymentCallResult<out T> {
    data class Success<T>(val data: T) : PaymentCallResult<T>
    data class Failure(val code: String, val message: String) : PaymentCallResult<Nothing>
}

class PaymentRepository(
    private val api: ApiService = RetrofitClient.api,
    private val gson: Gson = Gson()
) {
    // Step 1: ask the backend to start a payment
    suspend fun start(applicationId: String): PaymentCallResult<PaymentStartResponse> {
        return call { token -> api.startPayment("Bearer $token", applicationId) }
    }

    // Step 3: ask the backend to check with Stripe and save the payment.
    // Safe to call more than once (the backend says so).
    suspend fun confirm(applicationId: String, paymentId: String): PaymentCallResult<PaymentConfirmResponse> {
        return call { token -> api.confirmPayment("Bearer $token", applicationId, paymentId) }
    }

    // Shared code for both calls: gets the Firebase token, makes the call, and reads any error code
    private suspend fun <T> call(request: suspend (String) -> Response<T>): PaymentCallResult<T> {
        return try {
            val token = FirebaseAuth.getInstance().currentUser?.getIdToken(false)?.await()?.token
                ?: return PaymentCallResult.Failure("not_logged_in", "Please log in again.")

            val response = request(token)
            val body = response.body()
            if (response.isSuccessful && body != null) {
                return PaymentCallResult.Success(body)
            }

            // Not successful: read the error code, e.g. {"error": {"code": "already_paid", ...}}
            val code = try {
                response.errorBody()?.string()
                    ?.let { gson.fromJson(it, ApiErrorResponse::class.java) }
                    ?.error?.code
            } catch (e: JsonParseException) {
                null
            } ?: "unknown"
            PaymentCallResult.Failure(code, paymentErrorMessage(code))
        } catch (e: IOException) {
            // No connection to the server
            PaymentCallResult.Failure("network", paymentErrorMessage("network"))
        }
    }
}

// Remembers a payment that was started but not confirmed yet, so if the app closes mid-way
// we can call confirm again the next time My application opens.
// Saved on the phone (SharedPreferences), one entry per application.
object PendingPayment {
    private const val FILE = "pending_payments"

    fun save(context: Context, applicationId: String, paymentId: String) {
        context.getSharedPreferences(FILE, Context.MODE_PRIVATE)
            .edit().putString(applicationId, paymentId).apply()
    }

    fun get(context: Context, applicationId: String): String? {
        return context.getSharedPreferences(FILE, Context.MODE_PRIVATE)
            .getString(applicationId, null)
    }

    fun clear(context: Context, applicationId: String) {
        context.getSharedPreferences(FILE, Context.MODE_PRIVATE)
            .edit().remove(applicationId).apply()
    }
}