package ie.mtu.agenticlender.screens

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import ie.mtu.agenticlender.support.MAX_DESCRIPTION_LENGTH
import ie.mtu.agenticlender.support.SUPPORT_CATEGORIES
import ie.mtu.agenticlender.support.acknowledgementText
import ie.mtu.agenticlender.support.categoryLabel
import ie.mtu.agenticlender.support.submitSupportRequest
import ie.mtu.agenticlender.support.validateSupportRequest
import kotlinx.coroutines.launch

// AL-12 US-161 Submit a support request:
// a form with a category and a description, saved in Firestore,
// then an automatic acknowledgement with a reference number.
// The title "Get help" is in the app's top bar (navigation/AppNavigation.kt).
@Composable
fun SupportRequestScreen(
    // AL-13 US-162: opens the "Rate our service" screen
    onRateService: () -> Unit = {}
) {
    var category by remember { mutableStateOf("") }       // category code, e.g. "payment"
    var description by remember { mutableStateOf("") }
    var errorMessage by remember { mutableStateOf("") }
    var sending by remember { mutableStateOf(false) }
    var reference by remember { mutableStateOf("") }      // set once the request is saved

    val scope = rememberCoroutineScope()

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(16.dp)
    ) {
        // After sending: show the acknowledgement instead of the form
        if (reference.isNotEmpty()) {
            Acknowledgement(
                reference = reference,
                onSendAnother = {
                    // Clear everything so a new request can be written
                    category = ""
                    description = ""
                    reference = ""
                }
            )
        } else {
            // Before sending: show the form
            SupportForm(
                category = category,
                onCategoryChange = { category = it },
                description = description,
                onDescriptionChange = { description = it },
                errorMessage = errorMessage,
                sending = sending,
                onSend = {
                    // Check the form first
                    errorMessage = validateSupportRequest(category, description)
                    if (errorMessage.isEmpty()) {
                        // Save it in Firestore in the background
                        sending = true
                        scope.launch {
                            try {
                                reference = submitSupportRequest(category, description)
                            } catch (e: Exception) {
                                errorMessage = "Couldn't send your request: ${e.message}"
                            }
                            sending = false
                        }
                    }
                }
            )
        }

        // AL-13 US-162: a link to leave a rating, under the form or the acknowledgement
        Spacer(modifier = Modifier.height(24.dp))
        HorizontalDivider()
        Spacer(modifier = Modifier.height(8.dp))
        Text("Happy with our service? Let us know.")
        TextButton(onClick = onRateService) {
            Text("★ Rate our service")
        }
    }
}

// The form: category, description and the Send button
@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun SupportForm(
    category: String,
    onCategoryChange: (String) -> Unit,
    description: String,
    onDescriptionChange: (String) -> Unit,
    errorMessage: String,
    sending: Boolean,
    onSend: () -> Unit
) {
    var categoryExpanded by remember { mutableStateOf(false) }

    Text("Tell us what you need help with and our team will get back to you.")
    Spacer(modifier = Modifier.height(16.dp))

    // CATEGORY DROPDOWN (same style as the Property Checker dropdowns)
    ExposedDropdownMenuBox(
        expanded = categoryExpanded,
        onExpandedChange = { categoryExpanded = !categoryExpanded }
    ) {
        OutlinedTextField(
            value = if (category.isEmpty()) "" else categoryLabel(category),
            onValueChange = {},
            readOnly = true,
            label = { Text("Category") },
            modifier = Modifier
                .fillMaxWidth()
                .menuAnchor()
        )

        ExposedDropdownMenu(
            expanded = categoryExpanded,
            onDismissRequest = { categoryExpanded = false }
        ) {
            SUPPORT_CATEGORIES.forEach { (code, label) ->
                DropdownMenuItem(
                    text = { Text(label) },
                    onClick = {
                        onCategoryChange(code)
                        categoryExpanded = false
                    }
                )
            }
        }
    }

    Spacer(modifier = Modifier.height(8.dp))

    // DESCRIPTION
    OutlinedTextField(
        value = description,
        onValueChange = onDescriptionChange,
        label = { Text("Description") },
        minLines = 5,
        // Shows how many characters are used, e.g. "120 / 2000"
        supportingText = { Text("${description.length} / $MAX_DESCRIPTION_LENGTH") },
        modifier = Modifier.fillMaxWidth()
    )

    Spacer(modifier = Modifier.height(16.dp))

    if (errorMessage.isNotEmpty()) {
        Text(errorMessage, color = MaterialTheme.colorScheme.error)
        Spacer(modifier = Modifier.height(8.dp))
    }

    // SEND BUTTON
    Button(
        onClick = onSend,
        enabled = !sending, // stops double taps while it's sending
        modifier = Modifier.fillMaxWidth()
    ) {
        if (sending) {
            CircularProgressIndicator(modifier = Modifier.size(20.dp))
        } else {
            Text("Send request")
        }
    }
}

// The automatic acknowledgement with the reference number
@Composable
private fun Acknowledgement(reference: String, onSendAnother: () -> Unit) {
    Card(modifier = Modifier.fillMaxWidth()) {
        Column(modifier = Modifier.padding(16.dp)) {
            Text(
                "Request received",
                style = MaterialTheme.typography.titleLarge,
                fontWeight = FontWeight.Bold
            )
            Spacer(modifier = Modifier.height(8.dp))
            Text(acknowledgementText(reference))
            Spacer(modifier = Modifier.height(8.dp))

            // The reference on its own line, so it's easy to see. Long-press to copy it.
            Text("Reference number:")
            SelectionContainer {
                Text(reference, fontWeight = FontWeight.Bold)
            }
        }
    }

    Spacer(modifier = Modifier.height(16.dp))
    TextButton(onClick = onSendAnother) {
        Text("Send another request")
    }
}