"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { MAX_CHAT_MESSAGE_LENGTH, type ChatApiResponse } from "@/lib/chat";
import { MarkdownLite } from "@/components/markdown-lite";
import { Alert, Button, cn, Textarea } from "@/components/ui";

export type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  content: string;
};

// Neutral prompts (spec §4.6): nothing that invites goal framing in format_only mode.
const SUGGESTIONS = [
  "Explain today's biggest story in plain English",
  "What is an 8-K?",
  "What does ex-dividend mean?",
];

export function ChatClient({
  initialMessages,
  initialInput = "",
}: {
  initialMessages: ChatMessage[];
  /** Story 11.2: a question to start from ("Ask in chat" on a term), typed in but not sent. */
  initialInput?: string;
}) {
  const [messages, setMessages] = useState(initialMessages);
  const [input, setInput] = useState(initialInput);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const seq = useRef(0);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, sending]);

  async function send(text: string) {
    const message = text.trim();
    if (!message || sending) return;
    setError(null);
    setSending(true);
    setInput("");
    const localId = `local-${++seq.current}`;
    setMessages((m) => [...m, { id: localId, role: "user", content: message }]);
    // On failure, take the message back out and restore it to the input so the user can retry.
    const fail = (msg: string) => {
      setError(msg);
      setMessages((m) => m.filter((x) => x.id !== localId));
      setInput(message);
    };

    try {
      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message }),
      });
      const data = (await res.json().catch(() => null)) as ChatApiResponse | null;
      if (!res.ok || !data || "error" in data) {
        fail(data && "error" in data ? data.error : "The chat assistant is unavailable right now.");
        return;
      }
      setMessages((m) => [
        ...m,
        { id: `reply-${++seq.current}`, role: "assistant", content: data.reply },
      ]);
    } catch {
      fail("Couldn't reach the server. Check your connection and try again.");
    } finally {
      setSending(false);
    }
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    void send(input);
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="min-h-[18rem] space-y-4 rounded-[18px] border border-line bg-card p-4 sm:p-5" aria-live="polite">
        {messages.length === 0 ? (
          <div className="py-8 text-center">
            <p className="mb-4 text-sm text-fg-3">No messages today. Try one of these:</p>
            <div className="flex flex-wrap justify-center gap-2">
              {SUGGESTIONS.map((s) => (
                <button
                  key={s}
                  type="button"
                  onClick={() => void send(s)}
                  className="inline-flex min-h-11 items-center rounded-full border border-line-2 px-4 text-sm text-fg-2 hover:bg-hover hover:text-fg"
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        ) : (
          messages.map((m) => (
            <div key={m.id} className={cn("flex", m.role === "user" ? "justify-end" : "justify-start")}>
              <div
                className={cn(
                  "max-w-[85%] rounded-2xl px-4 py-2.5 text-[15px] leading-relaxed",
                  m.role === "user" ? "whitespace-pre-wrap bg-accent text-accent-fg" : "border border-line-2 bg-raised text-fg",
                )}
              >
                {/* The disclaimer banner above is permanent, and the chat service already prefixes the
                    first reply of the day with it, so the per-reply `disclaimer` field isn't repeated here. */}
                {m.role === "assistant" ? <MarkdownLite text={m.content} /> : m.content}
              </div>
            </div>
          ))
        )}
        {sending ? (
          <div className="flex justify-start">
            <div className="rounded-2xl border border-line-2 bg-raised px-4 py-2.5 text-sm text-fg-3">Thinking…</div>
          </div>
        ) : null}
        <div ref={bottomRef} />
      </div>

      {error ? <Alert tone="error">{error}</Alert> : null}

      <form onSubmit={onSubmit} className="flex items-end gap-2">
        <label htmlFor="chat-input" className="sr-only">
          Message
        </label>
        <Textarea
          id="chat-input"
          rows={2}
          maxLength={MAX_CHAT_MESSAGE_LENGTH}
          placeholder="Ask a question…"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              void send(input);
            }
          }}
          className="resize-none"
        />
        <Button type="submit" disabled={sending || !input.trim()}>
          Send
        </Button>
      </form>
    </div>
  );
}
