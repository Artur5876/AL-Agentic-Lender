package ie.mtu.agenticlender.screens

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import ie.mtu.agenticlender.messages.ChatMessage
import ie.mtu.agenticlender.messages.MAX_MESSAGE_LENGTH
import ie.mtu.agenticlender.messages.currentUid
import ie.mtu.agenticlender.messages.formatMessageTime
import ie.mtu.agenticlender.messages.isMine
import ie.mtu.agenticlender.messages.listenToMessages
import ie.mtu.agenticlender.messages.sendMessage
import ie.mtu.agenticlender.messages.senderLabel
import ie.mtu.agenticlender.messages.validateMessage
import kotlinx.coroutines.launch

// AL-10 US-141 Message my assigned broker or lending officer:
// one chat thread per application, updating in real time.
// The title "Messages" and the back arrow are in the app's top bar (navigation/AppNavigation.kt).
@Composable
fun MessagesScreen(applicationId: String) {
    var messages by remember { mutableStateOf<List<ChatMessage>>(emptyList()) }
    var loading by remember { mutableStateOf(true) }
    var errorMessage by remember { mutableStateOf("") }
    var newText by remember { mutableStateOf("") }
    var sending by remember { mutableStateOf(false) }

    val myUid = currentUid()
    val scope = rememberCoroutineScope()
    val listState = rememberLazyListState() // lets us scroll the list from code

    // Start listening when the screen opens, and stop when it closes
    DisposableEffect(applicationId) {
        val registration = listenToMessages(
            applicationId = applicationId,
            onChange = { latest ->
                messages = latest
                loading = false
            },
            onError = { message ->
                errorMessage = message
                loading = false
            }
        )
        onDispose { registration.remove() }
    }

    // Whenever a message is added, scroll down to the newest one
    LaunchedEffect(messages.size) {
        if (messages.isNotEmpty()) {
            listState.animateScrollToItem(messages.size - 1)
        }
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .imePadding() // moves the typing box up above the keyboard
    ) {
        Text(
            text = "Application $applicationId",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp)
        )

        // THE MESSAGES (takes all the space above the typing box)
        Box(modifier = Modifier.weight(1f).fillMaxWidth()) {
            when {
                loading -> CircularProgressIndicator(modifier = Modifier.align(Alignment.Center))
                messages.isEmpty() -> Text(
                    "No messages yet. Ask your broker anything about your application.",
                    modifier = Modifier.align(Alignment.Center).padding(24.dp)
                )
                else -> LazyColumn(
                    state = listState,
                    contentPadding = PaddingValues(horizontal = 16.dp, vertical = 8.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    items(messages, key = { it.id }) { message ->
                        MessageBubble(message, myUid)
                    }
                }
            }
        }

        if (errorMessage.isNotEmpty()) {
            Text(
                errorMessage,
                color = MaterialTheme.colorScheme.error,
                modifier = Modifier.padding(horizontal = 16.dp)
            )
        }

        // TYPING BOX AND SEND BUTTON
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(8.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            OutlinedTextField(
                value = newText,
                // Stop typing at the limit, so the message can never be too long
                onValueChange = { if (it.length <= MAX_MESSAGE_LENGTH) newText = it },
                placeholder = { Text("Type a message") },
                maxLines = 4,
                modifier = Modifier.weight(1f)
            )
            Spacer(modifier = Modifier.width(8.dp))
            Button(
                onClick = {
                    errorMessage = validateMessage(newText)
                    if (errorMessage.isEmpty()) {
                        val textToSend = newText
                        sending = true
                        scope.launch {
                            try {
                                sendMessage(applicationId, textToSend)
                                newText = "" // clear the box once it's sent
                            } catch (e: Exception) {
                                errorMessage = "Couldn't send your message: ${e.message}"
                            }
                            sending = false
                        }
                    }
                },
                enabled = !sending // stops double taps while it's sending
            ) {
                Text("Send")
            }
        }
    }
}

// One message: who sent it, the text in a coloured bubble, and the time.
// My messages are on the right in the app's colour; staff messages are on the left in grey.
@Composable
private fun MessageBubble(message: ChatMessage, myUid: String?) {
    val mine = isMine(message, myUid)

    Column(
        modifier = Modifier.fillMaxWidth(),
        horizontalAlignment = if (mine) Alignment.End else Alignment.Start
    ) {
        Text(
            text = senderLabel(message, myUid),
            style = MaterialTheme.typography.labelSmall,
            fontWeight = FontWeight.Bold
        )
        Surface(
            shape = RoundedCornerShape(16.dp),
            color = if (mine) MaterialTheme.colorScheme.primaryContainer
            else MaterialTheme.colorScheme.surfaceVariant,
            modifier = Modifier.widthIn(max = 280.dp) // long messages wrap instead of filling the screen
        ) {
            Text(message.text, modifier = Modifier.padding(12.dp))
        }
        Text(
            text = formatMessageTime(message.sentAt),
            style = MaterialTheme.typography.labelSmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant
        )
    }
}