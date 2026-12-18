package ie.mtu.agenticlender.screens

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import ie.mtu.agenticlender.review.MAX_COMMENT_LENGTH
import ie.mtu.agenticlender.review.ratingLabel
import ie.mtu.agenticlender.review.submitReview
import ie.mtu.agenticlender.review.validateReview
import kotlinx.coroutines.launch

// AL-13 US-162 Rate and review the service:
// pick 1 to 5 stars, add an optional comment, and it's saved in Firestore.
// The title "Rate our service" is in the app's top bar (navigation/AppNavigation.kt).
@Composable
fun ReviewScreen() {
    var rating by remember { mutableStateOf(0) }      // 0 = no star picked yet
    var comment by remember { mutableStateOf("") }
    var errorMessage by remember { mutableStateOf("") }
    var sending by remember { mutableStateOf(false) }
    var sent by remember { mutableStateOf(false) }    // true once the review is saved

    val scope = rememberCoroutineScope()

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(16.dp)
    ) {
        if (sent) {
            // After sending: a thank-you message instead of the form
            Card(modifier = Modifier.fillMaxWidth()) {
                Column(modifier = Modifier.padding(16.dp)) {
                    Text(
                        "Thank you!",
                        style = MaterialTheme.typography.titleLarge,
                        fontWeight = FontWeight.Bold
                    )
                    Spacer(modifier = Modifier.height(8.dp))
                    Text("Your feedback helps us improve our service.")
                }
            }
        } else {
            Text("How would you rate our service?", style = MaterialTheme.typography.titleMedium)
            Spacer(modifier = Modifier.height(8.dp))

            // FIVE STARS: tap one to pick the rating (e.g. the 3rd star = 3 out of 5)
            Row {
                for (star in 1..5) {
                    Text(
                        text = if (star <= rating) "★" else "☆",
                        fontSize = 40.sp,
                        color = MaterialTheme.colorScheme.primary,
                        modifier = Modifier
                            .clickable { rating = star }
                            .padding(4.dp)
                    )
                }
            }
            Text(ratingLabel(rating))

            Spacer(modifier = Modifier.height(16.dp))

            // OPTIONAL COMMENT
            OutlinedTextField(
                value = comment,
                onValueChange = { comment = it },
                label = { Text("Comment (optional)") },
                minLines = 4,
                // Shows how many characters are used, e.g. "120 / 1000"
                supportingText = { Text("${comment.length} / $MAX_COMMENT_LENGTH") },
                modifier = Modifier.fillMaxWidth()
            )

            Spacer(modifier = Modifier.height(16.dp))

            if (errorMessage.isNotEmpty()) {
                Text(errorMessage, color = MaterialTheme.colorScheme.error)
                Spacer(modifier = Modifier.height(8.dp))
            }

            // SEND BUTTON
            Button(
                onClick = {
                    // Check the form first
                    errorMessage = validateReview(rating, comment)
                    if (errorMessage.isEmpty()) {
                        // Save it in Firestore in the background
                        sending = true
                        scope.launch {
                            try {
                                submitReview(rating, comment)
                                sent = true
                            } catch (e: Exception) {
                                errorMessage = "Couldn't send your review: ${e.message}"
                            }
                            sending = false
                        }
                    }
                },
                enabled = !sending, // stops double taps while it's sending
                modifier = Modifier.fillMaxWidth()
            ) {
                if (sending) {
                    CircularProgressIndicator(modifier = Modifier.size(20.dp))
                } else {
                    Text("Send review")
                }
            }
        }
    }
}