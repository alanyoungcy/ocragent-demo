"use client";

import { useState } from "react";
import type { ChatMessage } from "@/lib/types";

const SUGGESTIONS = [
  "What is the closing market value?",
  "List equity holdings with symbols",
  "Who is the account holder?",
];

type Props = {
  messages: ChatMessage[];
  loading: boolean;
  error?: string;
  ready: boolean;
  onSend: (message: string) => void;
};

export function ChatPanel({ messages, loading, error, ready, onSend }: Props) {
  const [input, setInput] = useState("");

  const submit = (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || loading || !ready) return;
    onSend(trimmed);
    setInput("");
  };

  return (
    <section className="panel chat-panel">
      <div className="panel-toolbar">
        <div>
          <h2>Document Chat</h2>
          <p className="muted">Ask questions grounded in parsed Markdown and extraction</p>
        </div>
      </div>

      {!ready ? (
        <div className="empty-state">
          <p>Parse or extract a document first, then chat about its contents.</p>
        </div>
      ) : (
        <>
          <div className="chat-suggestions">
            {SUGGESTIONS.map((s) => (
              <button key={s} type="button" className="chip-btn" onClick={() => submit(s)}>
                {s}
              </button>
            ))}
          </div>

          <div className="chat-thread">
            {messages.length === 0 ? (
              <p className="muted">Try a suggested question to start the conversation.</p>
            ) : (
              messages.map((msg, idx) => (
                <div
                  key={`${msg.role}-${idx}`}
                  className={`chat-bubble ${msg.role === "assistant" ? "assistant" : "user"}`}
                >
                  <span className="chat-role">{msg.role === "assistant" ? "Agent" : "You"}</span>
                  <p>{msg.content}</p>
                </div>
              ))
            )}
            {loading ? (
              <div className="chat-bubble assistant">
                <span className="chat-role">Agent</span>
                <p className="muted">Thinking…</p>
              </div>
            ) : null}
          </div>

          {error ? <p className="error-banner">{error}</p> : null}

          <form
            className="chat-input"
            onSubmit={(e) => {
              e.preventDefault();
              submit(input);
            }}
          >
            <input
              type="text"
              placeholder="Ask about holdings, balances, periods…"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              disabled={loading}
            />
            <button type="submit" className="primary-btn" disabled={loading || !input.trim()}>
              Send
            </button>
          </form>
        </>
      )}
    </section>
  );
}
