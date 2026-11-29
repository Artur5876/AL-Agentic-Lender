import { useEffect, useRef, useState } from "react";
import { useAuth } from "../auth";
import { MAX_MESSAGE_LENGTH, sendMessage, useMessages, validateMessage, type ChatMessage } from "../hooks/useMessages";

const timeFmt = new Intl.DateTimeFormat("en-IE", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

// AL-27 / US-255: staff read the borrower's messages and reply, in the same thread the mobile app uses.
export default function MessageThread({ applicationId, borrowerName }: { applicationId: string; borrowerName: string }) {
  const { user, role } = useAuth();
  const { messages, loading, error } = useMessages(applicationId);
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [sendError, setSendError] = useState<string | null>(null);
  const bottom = useRef<HTMLDivElement>(null);

  // Keep the newest message in view when the thread changes.
  useEffect(() => {
    bottom.current?.scrollIntoView?.({ block: "end" });
  }, [messages.length]);

  const label = (m: ChatMessage) => {
    if (m.senderId === user?.uid) return "You";
    if (m.senderRole === "borrower") return borrowerName;
    return m.senderRole === "underwriter" ? "Lending officer" : "Broker";
  };

  async function onSend() {
    if (!role) return;
    const problem = validateMessage(text);
    if (problem) {
      setSendError(problem);
      return;
    }
    setSending(true);
    setSendError(null);
    try {
      await sendMessage(applicationId, role, text);
      setText(""); // the live listener adds the message to the thread
    } catch (e) {
      setSendError(e instanceof Error ? e.message : "Could not send the message.");
    } finally {
      setSending(false);
    }
  }

  return (
    <section className="rounded-xl bg-white p-5 shadow">
      <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Messages with the borrower</h3>

      {error && <p className="rounded bg-red-50 p-3 text-sm text-red-700">Could not load the messages: {error}</p>}
      {loading && !error && <p className="text-sm text-slate-500">Loading messages…</p>}
      {!loading && !error && messages.length === 0 && (
        <p className="text-sm text-slate-500">No messages yet. The borrower can write to you from the app.</p>
      )}

      {messages.length > 0 && (
        <ul className="max-h-80 space-y-3 overflow-y-auto pr-1" aria-live="polite">
          {messages.map((m) => {
            const mine = m.senderId === user?.uid;
            return (
              <li key={m.id} className={`flex flex-col ${mine ? "items-end" : "items-start"}`}>
                <span className="mb-0.5 text-xs text-slate-500">{label(m)}</span>
                <div
                  className={`max-w-[80%] whitespace-pre-wrap break-words rounded-2xl px-3 py-2 text-sm ${
                    mine ? "bg-indigo-600 text-white" : "bg-slate-100 text-slate-900"
                  }`}
                >
                  {m.text}
                </div>
                <span className="mt-0.5 text-xs text-slate-400">{m.sentAt ? timeFmt.format(m.sentAt) : "Sending…"}</span>
              </li>
            );
          })}
          <div ref={bottom} />
        </ul>
      )}

      <div className="mt-4 border-t border-slate-100 pt-4">
        <label htmlFor="reply" className="mb-1 block text-xs text-slate-500">
          Reply
        </label>
        <textarea
          id="reply"
          rows={3}
          value={text}
          maxLength={MAX_MESSAGE_LENGTH}
          onChange={(e) => {
            setText(e.target.value);
            setSendError(null);
          }}
          onKeyDown={(e) => {
            if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) void onSend();
          }}
          placeholder="Type your reply to the borrower"
          className="w-full rounded border border-slate-300 p-2 text-sm"
        />
        <div className="mt-2 flex items-center gap-3">
          <button
            onClick={() => void onSend()}
            disabled={sending || !text.trim()}
            className="rounded bg-indigo-600 px-3 py-1.5 text-sm text-white hover:bg-indigo-700 disabled:opacity-50"
          >
            {sending ? "Sending…" : "Send reply"}
          </button>
          <span className="text-xs text-slate-400">
            {text.length}/{MAX_MESSAGE_LENGTH} · Ctrl+Enter to send
          </span>
        </div>
        {sendError && <p className="mt-2 text-sm text-red-700">{sendError}</p>}
      </div>
    </section>
  );
}
