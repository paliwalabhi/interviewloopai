import { type KeyboardEvent, type SubmitEvent, useState } from "react";

import type { ChatMessage } from "./transcript";

const who: Record<ChatMessage["role"], string> = {
  candidate: "You",
  interviewer: "Interviewer",
  streaming: "Interviewer",
  hint: "Hint",
  hint_offer: "Interviewer",
  stage: "",
  notice: "",
};

export function MessageList({ messages }: { messages: readonly ChatMessage[] }) {
  return (
    <ol className="messages" role="log" aria-live="polite" aria-label="Conversation">
      {messages.map((m) => (
        <li key={m.key} className={`message message-${m.role}`} data-role={m.role}>
          {who[m.role] && (
            <span className="message-who">
              {m.role === "hint" ? `Hint ${m.level}` : who[m.role]}
            </span>
          )}
          <span className="message-text">{m.text}</span>
        </li>
      ))}
    </ol>
  );
}

export interface ChatPanelProps {
  messages: readonly ChatMessage[];
  disabled: boolean;
  sending: boolean;
  onSend: (text: string) => Promise<void>;
}

export function ChatPanel({ messages, disabled, sending, onSend }: ChatPanelProps) {
  const [draft, setDraft] = useState("");
  const blank = draft.trim() === "";

  const submit = (): void => {
    if (blank || disabled || sending) return;
    const text = draft;
    setDraft("");
    void onSend(text);
  };
  const onSubmit = (e: SubmitEvent<HTMLFormElement>): void => {
    e.preventDefault();
    submit();
  };
  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>): void => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      submit();
    }
  };

  return (
    <section className="chat" aria-label="Chat">
      <MessageList messages={messages} />
      <form className="composer" onSubmit={onSubmit}>
        <label htmlFor="turn" className="visually-hidden">
          Your message
        </label>
        <textarea
          id="turn"
          value={draft}
          maxLength={20000}
          placeholder={
            disabled
              ? "The interview is over."
              : "Type your answer. Enter sends, Shift+Enter adds a line."
          }
          disabled={disabled}
          onChange={(e) => {
            setDraft(e.target.value);
          }}
          onKeyDown={onKeyDown}
        />
        <button type="submit" disabled={disabled || sending || blank}>
          {sending ? "Sending" : "Send"}
        </button>
      </form>
    </section>
  );
}
