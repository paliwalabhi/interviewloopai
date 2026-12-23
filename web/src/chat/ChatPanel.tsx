import {
  type ClipboardEvent,
  type KeyboardEvent,
  type SubmitEvent,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from "react";

import { chatPasteSignal, type IntegritySignal } from "../editor/integrity";
import type { ChatMessage } from "./transcript";

const who: Record<ChatMessage["role"], string> = {
  candidate: "You",
  interviewer: "Interviewer",
  streaming: "Interviewer",
  hint: "Hint",
  hint_offer: "Interviewer",
  end: "",
  notice: "",
};

/** A spoken turn's words, with a way to fix what speech to text got wrong. */
function Correctable({
  seq,
  text,
  onCorrect,
}: {
  seq: number;
  text: string;
  onCorrect: (seq: number, text: string) => Promise<void>;
}) {
  const [editing, setEditing] = useState<string | null>(null);
  if (editing === null) {
    return (
      <button
        type="button"
        className="message-text correctable"
        title="Correct what was heard"
        onClick={() => {
          setEditing(text);
        }}
      >
        {text}
      </button>
    );
  }
  const save = (e: SubmitEvent<HTMLFormElement>): void => {
    e.preventDefault();
    const words = editing.trim();
    setEditing(null);
    if (words && words !== text) void onCorrect(seq, words);
  };
  return (
    <form className="correction" onSubmit={save}>
      <label className="visually-hidden" htmlFor={`correct-${seq}`}>
        Correct what was heard
      </label>
      <textarea
        id={`correct-${seq}`}
        value={editing}
        maxLength={20000}
        onChange={(e) => {
          setEditing(e.target.value);
        }}
      />
      <button type="submit">Save</button>
      <button
        type="button"
        onClick={() => {
          setEditing(null);
        }}
      >
        Cancel
      </button>
    </form>
  );
}

export function MessageList({
  messages,
  onCorrect,
}: {
  messages: readonly ChatMessage[];
  /** Given, spoken turns of the candidate's can be corrected by clicking them. */
  onCorrect?: ((seq: number, text: string) => Promise<void>) | undefined;
}) {
  // The newest message stays in view, unless the reader has scrolled back.
  const list = useRef<HTMLOListElement>(null);
  const following = useRef(true);
  const height = useRef(0);
  const toEnd = (): void => {
    if (list.current && following.current) list.current.scrollTop = list.current.scrollHeight;
  };
  const onScroll = (): void => {
    const el = list.current;
    if (el) following.current = el.scrollHeight - el.scrollTop - el.clientHeight < 40;
  };
  const last = messages.at(-1);
  // Not only the last message: a quick reply can arrive in the same render as the turn.
  const sent = messages.findLast((m) => m.role === "candidate")?.key;
  const seen = useRef(sent);
  useLayoutEffect(() => {
    // Sending a message of their own brings the reader back to the end.
    if (sent !== seen.current) following.current = true;
    seen.current = sent;
    toEnd();
  }, [sent, last?.key, last?.text]);
  useEffect(() => {
    if (!list.current) return;
    const observer = new ResizeObserver(() => {
      // A list shown for the first time, or again, opens at the end.
      const now = list.current?.clientHeight ?? 0;
      if (height.current === 0) following.current = true;
      height.current = now;
      toEnd();
    });
    observer.observe(list.current);
    return () => {
      observer.disconnect();
    };
  }, []);

  return (
    <ol
      ref={list}
      onScroll={onScroll}
      className="messages"
      role="log"
      aria-live="polite"
      aria-label="Conversation"
    >
      {messages.map((m) => (
        <li key={m.key} className={`message message-${m.role}`} data-role={m.role}>
          {who[m.role] && (
            <span className="message-who">
              {m.role === "hint" ? `Hint ${m.level}` : who[m.role]}
            </span>
          )}
          {m.role === "candidate" && m.correctable !== undefined && onCorrect ? (
            <Correctable seq={m.correctable} text={m.text} onCorrect={onCorrect} />
          ) : (
            <span className="message-text">{m.text}</span>
          )}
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
  /** Called with the length of each paste into the box. The text never leaves the browser. */
  onPaste?: (signal: IntegritySignal) => void;
  /** Corrects a spoken turn. Not given after the end, when nothing can be corrected. */
  onCorrect?: ((seq: number, text: string) => Promise<void>) | undefined;
}

export function ChatPanel({
  messages,
  disabled,
  sending,
  onSend,
  onPaste,
  onCorrect,
}: ChatPanelProps) {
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

  const onPasteText = (e: ClipboardEvent<HTMLTextAreaElement>): void => {
    const signal = chatPasteSignal(e.clipboardData.getData("text/plain"));
    if (signal !== null) onPaste?.(signal);
  };

  return (
    <section className="chat" aria-label="Chat">
      <MessageList messages={messages} onCorrect={onCorrect} />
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
          onPaste={onPasteText}
        />
        <button type="submit" className="primary" disabled={disabled || sending || blank}>
          {sending ? "Sending" : "Send"}
        </button>
      </form>
    </section>
  );
}
