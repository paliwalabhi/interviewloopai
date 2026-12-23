import {
  type CSSProperties,
  type ReactNode,
  useCallback,
  useEffect,
  useReducer,
  useRef,
} from "react";

import type { LogEvent, SessionState } from "../api/schemas";
import { VoiceConnection } from "./connection";
import { initialVoice, voiceReducer, voiceStatus, type VoiceStatus } from "./state";

const LABELS: Record<VoiceStatus, string> = {
  connecting: "Connecting",
  listening: "Listening",
  speaking: "Speaking",
  off: "Off",
};

export interface VoicePanelProps {
  sessionId: string;
  /** False once the interview is over: the microphone closes. */
  live: boolean;
  onEvent: (event: LogEvent) => void;
  onState: (state: SessionState) => void;
  /** Shown when nothing is being spoken: the interviewer's last line, unless it shows elsewhere. */
  latest: string | null;
  /** Called when voice stops working, so the page can show the place to type. */
  onFailed: () => void;
  /** Buttons placed beside Mute. */
  children: ReactNode;
}

/** The microphone, the speaker and what is being heard. Typing still works beside it. */
export function VoicePanel({
  sessionId,
  live,
  onEvent,
  onState,
  latest,
  onFailed,
  children,
}: VoicePanelProps) {
  const [voice, dispatch] = useReducer(voiceReducer, initialVoice);
  const connection = useRef<VoiceConnection | null>(null);
  const handlers = useRef({ onEvent, onState });
  handlers.current = { onEvent, onState };

  useEffect(() => {
    if (!live) return;
    const link = new VoiceConnection(sessionId, {
      action: dispatch,
      event: (e) => {
        handlers.current.onEvent(e);
      },
      state: (s) => {
        handlers.current.onState(s);
      },
    });
    connection.current = link;
    void link.start();
    return () => {
      link.close();
      connection.current = null;
    };
  }, [sessionId, live]);

  const failed = live && voice.reason !== null;
  const failedRef = useRef(onFailed);
  failedRef.current = onFailed;
  useEffect(() => {
    if (failed) failedRef.current();
  }, [failed]);

  const toggleMute = useCallback(() => {
    connection.current?.setMuted(!voice.muted);
  }, [voice.muted]);

  const status = live ? voiceStatus(voice) : "off";
  const muted = live && voice.muted;
  const line = voice.line?.text ?? latest;
  // Speech is rarely louder than 0.125, so this fills the ring at a normal voice.
  const ring = { "--level": Math.min(1, voice.level * 8) } as CSSProperties;
  return (
    <section className="voice" aria-label="Voice">
      <div className={`voice-mic voice-${status}`} style={ring} aria-hidden="true" />
      <p className={`voice-status voice-${status}`} role="status">
        {muted ? "Muted" : LABELS[status]}
      </p>
      {live && voice.reason && <p className="voice-reason">{voice.reason}</p>}
      {line && (
        <p className="voice-line" data-kind={voice.line?.kind}>
          {line}
        </p>
      )}
      {(voice.finals.length > 0 || voice.interim) && (
        <ol className="captions" aria-label="Captions">
          {voice.finals.map((text, i) => (
            <li key={`${i}-${text}`}>{text}</li>
          ))}
          {voice.interim && <li className="caption-interim">{voice.interim}</li>}
        </ol>
      )}
      <div className="voice-controls">
        {live && voice.ready && (
          <button type="button" className="mute" onClick={toggleMute} aria-pressed={voice.muted}>
            {voice.muted ? "Unmute" : "Mute"}
          </button>
        )}
        {children}
      </div>
    </section>
  );
}
