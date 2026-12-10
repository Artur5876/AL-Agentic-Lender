package ie.mtu.agenticlender.api

import ie.mtu.agenticlender.BuildConfig
import retrofit2.Retrofit
import retrofit2.converter.gson.GsonConverterFactory

import okhttp3.OkHttpClient
import java.net.Proxy
import java.util.concurrent.TimeUnit

object RetrofitClient {

    // the api address comes from server.ip in local.properties
    private val BASE_URL =
        "http://${BuildConfig.SERVER_IP}:8000/"

    private val client = OkHttpClient.Builder()
        .proxy(Proxy.NO_PROXY)
        .connectTimeout(30, TimeUnit.SECONDS)
        .readTimeout(30, TimeUnit.SECONDS)
        .writeTimeout(30, TimeUnit.SECONDS)
        .build()

    val api: ApiService by lazy {
        Retrofit.Builder()
            .baseUrl(BASE_URL)
            .client(client)
            .addConverterFactory(GsonConverterFactory.create())
            .build()
            .create(ApiService::class.java)
    }
}