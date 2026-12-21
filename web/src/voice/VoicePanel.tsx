import { useCallback, useEffect, useReducer, useRef } from "react";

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
}

/** The microphone, the speaker and what is being heard. Typing still works beside it. */
export function VoicePanel({ sessionId, live, onEvent, onState }: VoicePanelProps) {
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

  const toggleMute = useCallback(() => {
    connection.current?.setMuted(!voice.muted);
  }, [voice.muted]);

  const status = live ? voiceStatus(voice) : "off";
  return (
    <section className="voice" aria-label="Voice">
      <p className={`voice-status voice-${status}`} role="status">
        {LABELS[status]}
        {voice.muted && live ? ", muted" : ""}
      </p>
      {live && voice.reason && <p className="voice-reason">{voice.reason}</p>}
      {voice.line && (
        <p className="voice-line" data-kind={voice.line.kind}>
          {voice.line.text}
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
      {live && voice.ready && (
        <button type="button" className="mute" onClick={toggleMute} aria-pressed={voice.muted}>
          {voice.muted ? "Unmute" : "Mute"}
        </button>
      )}
    </section>
  );
}
