package ie.mtu.agenticlender.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import android.util.Log
import com.google.firebase.FirebaseNetworkException
import ie.mtu.agenticlender.BuildConfig
import ie.mtu.agenticlender.ui.PasswordField
import com.google.firebase.auth.FirebaseAuth
import com.google.firebase.auth.FirebaseAuthInvalidCredentialsException
import com.google.firebase.auth.FirebaseAuthInvalidUserException


@Composable
fun LoginScreen(
    onLoginSuccess: () -> Unit,
    onRegisterClick: () -> Unit
) {

    var email by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }

    var errorMessage by remember { mutableStateOf("") }
    var successMessage by remember { mutableStateOf("") }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(24.dp),
        horizontalAlignment = Alignment.CenterHorizontally
    ) {

        Spacer(modifier = Modifier.height(48.dp))

        // LOGO: a circle in the app's main colour with "AL" in white
        Box(
            modifier = Modifier
                .size(88.dp)
                .clip(CircleShape)
                .background(MaterialTheme.colorScheme.primary),
            contentAlignment = Alignment.Center
        ) {
            Text(
                text = "AL",
                style = MaterialTheme.typography.headlineLarge,
                fontWeight = FontWeight.Bold,
                color = MaterialTheme.colorScheme.onPrimary
            )
        }

        Spacer(modifier = Modifier.height(16.dp))

        // APP NAME: bold, in the app's main colour
        Text(
            text = "Agentic Lender",
            style = MaterialTheme.typography.headlineMedium,
            fontWeight = FontWeight.Bold,
            color = MaterialTheme.colorScheme.primary
        )

        // SHORT TAGLINE under the name, in a softer grey
        Text(
            text = "Smarter mortgage decisions",
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant
        )

        Spacer(modifier = Modifier.height(32.dp))

        // "Sign in to continue" as a small heading, lined up with the left of the form
        Text(
            text = "Sign in to continue",
            style = MaterialTheme.typography.titleMedium,
            modifier = Modifier.fillMaxWidth()
        )

        Spacer(modifier = Modifier.height(12.dp))

        OutlinedTextField(
            value = email,
            onValueChange = {
                email = it
            },
            label = { Text("Email") },
            modifier = Modifier.fillMaxWidth()
        )

        Spacer(modifier = Modifier.height(12.dp))

        // password is hidden as dots, with a show/hide button
        PasswordField(
            value = password,
            onValueChange = { password = it },
            label = "Password",
            modifier = Modifier.fillMaxWidth()
        )

        Spacer(modifier = Modifier.height(20.dp))

        Button(
            onClick = {

                errorMessage = ""
                successMessage = ""

                when {

                    email.isBlank() ->
                        errorMessage = "Email is required"

                    !android.util.Patterns.EMAIL_ADDRESS
                        .matcher(email)
                        .matches() ->
                        errorMessage = "Enter a valid email address"

                    password.isBlank() ->
                        errorMessage = "Password is required"

                    else -> {

                        FirebaseAuth.getInstance()
                            .signInWithEmailAndPassword(email, password)
                            .addOnSuccessListener {

                                successMessage = "Login successful"
                                onLoginSuccess()

                            }
                            .addOnFailureListener { exception ->
                                Log.e("LoginScreen", "Firebase sign-in failed", exception)
                                errorMessage = when (exception) {
                                    is FirebaseNetworkException ->
                                        "Cannot reach Firebase Auth emulator at ${BuildConfig.SERVER_IP}:9099. Check that it is running."
                                    is FirebaseAuthInvalidCredentialsException,
                                    is FirebaseAuthInvalidUserException ->
                                        "Invalid email or password"
                                    else ->
                                        exception.localizedMessage ?: "Sign-in failed"
                                }

                            }
                    }
                }
            },
            modifier = Modifier.fillMaxWidth()
        ) {
            Text("Sign In")
        }

        Spacer(modifier = Modifier.height(12.dp))

        OutlinedButton(
            onClick = {
                onRegisterClick()
            },
            modifier = Modifier.fillMaxWidth()
        ) {
            Text("Create Account")
        }

        // AL-2 US-102: Logout is now in the top bar once you're signed in (navigation/AppNavigation.kt)

        Spacer(modifier = Modifier.height(16.dp))

        if (errorMessage.isNotEmpty()) {

            Text(
                text = errorMessage,
                color = MaterialTheme.colorScheme.error
            )
        }

        if (successMessage.isNotEmpty()) {

            Text(
                text = successMessage,
                color = MaterialTheme.colorScheme.primary
            )
        }
    }
}