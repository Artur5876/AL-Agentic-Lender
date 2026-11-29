import { useEffect, useState } from "react";
import { addDoc, collection, onSnapshot, orderBy, query, serverTimestamp } from "firebase/firestore";
import { auth, db } from "../firebase";
import type { Role } from "../types";

// AL-27 / US-255: the borrower message thread, shared with the mobile app (US-141).
// One thread per application: applications/{id}/messages (docs/data-model.md, firestore.rules).

// Same limit as firebase/firestore.rules.
export const MAX_MESSAGE_LENGTH = 2000;

export interface ChatMessage {
  id: string;
  senderId: string;
  senderRole: string; // "borrower", "broker" or "underwriter"
  text: string;
  sentAt: Date | null; // null for a moment after sending, until the server time arrives
}

/** Live thread, oldest first. The security rules decide who may read it. */
export function useMessages(applicationId: string | undefined) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!applicationId) return;
    const q = query(collection(db, "applications", applicationId, "messages"), orderBy("sentAt", "asc"));
    return onSnapshot(
      q,
      (snap) => {
        setMessages(
          snap.docs.map((d) => {
            // "estimate": a message just sent shows the local time until the server time comes back.
            const data = d.data({ serverTimestamps: "estimate" });
            return {
              id: d.id,
              senderId: String(data.senderId ?? ""),
              senderRole: String(data.senderRole ?? ""),
              text: String(data.text ?? ""),
              sentAt: data.sentAt?.toDate?.() ?? null,
            };
          }),
        );
        setError(null);
        setLoading(false);
      },
      (err) => {
        setError(err.message);
        setLoading(false);
      },
    );
  }, [applicationId]);

  return { messages, loading, error };
}

/** What is wrong with a message, or "" when it can be sent. */
export function validateMessage(text: string): string {
  const t = text.trim();
  if (!t) return "Please type a message.";
  if (t.length > MAX_MESSAGE_LENGTH) return `Please keep the message under ${MAX_MESSAGE_LENGTH} characters.`;
  return "";
}

/**
 * Add a message to the thread. Exactly the four fields the rules allow; sentAt is the server time.
 * Throws if it fails (for example when the user may not write to this thread).
 */
export async function sendMessage(applicationId: string, role: Role, text: string): Promise<void> {
  const uid = auth.currentUser?.uid;
  if (!uid) throw new Error("You are signed out. Please sign in again.");
  const problem = validateMessage(text);
  if (problem) throw new Error(problem);
  await addDoc(collection(db, "applications", applicationId, "messages"), {
    senderId: uid,
    senderRole: role,
    text: text.trim(),
    sentAt: serverTimestamp(),
  });
}
