// One spoken interview's link to the server: the microphone, the voice socket and the speaker.
// It decides nothing about turns. It sends what it hears, plays what it is sent, and stops a line
// when the candidate talks over it (docs/voice.md).

import type { LogEvent, SessionState } from "../api/schemas";
import captureUrl from "./capture.worklet.ts?worker&url";
import type { CapturedFrame } from "./capture.worklet";
import {
  decodeVoiceFrame,
  muteFrame,
  pcm16ToFloat,
  playedFrame,
  talkedOverFrame,
  type VoiceFrame,
} from "./frames";
import { Player } from "./player";
import type { VoiceAction } from "./state";
import { TalkOver } from "./talkover";

const FRAME_MS = 100;
/** The server closes with this code, and a reason to show, when speech could pass the spending cap. */
const SPEND_CAP_CLOSE = 4402;

export interface VoiceHandlers {
  action: (action: VoiceAction) => void;
  event: (event: LogEvent) => void;
  state: (state: SessionState) => void;
}

export function voiceUrl(sessionId: string, where: Location = window.location): string {
  const scheme = where.protocol === "https:" ? "wss" : "ws";
  return `${scheme}://${where.host}/api/sessions/${encodeURIComponent(sessionId)}/voice`;
}

function isCaptured(value: unknown): value is CapturedFrame {
  if (typeof value !== "object" || value === null) return false;
  const v = value as Record<string, unknown>;
  return v.pcm instanceof ArrayBuffer && typeof v.level === "number";
}

export class VoiceConnection {
  private readonly handlers: VoiceHandlers;
  private readonly sessionId: string;
  private socket: WebSocket | null = null;
  private ctx: AudioContext | null = null;
  private stream: MediaStream | null = null;
  private player: Player | null = null;
  private readonly talkOver = new TalkOver();
  private muted = false;
  private closed = false;

  constructor(sessionId: string, handlers: VoiceHandlers) {
    this.sessionId = sessionId;
    this.handlers = handlers;
  }

  async start(): Promise<void> {
    try {
      this.stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
    } catch {
      this.handlers.action({
        type: "closed",
        reason: "The microphone could not be opened, so type your answers instead.",
      });
      return;
    }
    if (this.closed) {
      this.stopStream();
      return;
    }
    try {
      const ctx = new AudioContext();
      this.ctx = ctx;
      this.player = new Player(ctx, (id, playedMs) => {
        this.send(playedFrame(id, playedMs, true));
        this.handlers.action({ type: "line_ended", utterance_id: id });
      });
      await ctx.audioWorklet.addModule(captureUrl);
      const capture = new AudioWorkletNode(ctx, "interviewloop-capture");
      capture.port.onmessage = (message: MessageEvent<unknown>) => {
        if (isCaptured(message.data)) this.heard(message.data);
      };
      ctx.createMediaStreamSource(this.stream).connect(capture);
      this.open();
    } catch {
      this.close();
      this.handlers.action({
        type: "closed",
        reason: "Voice could not start, so type your answers instead.",
      });
    }
  }

  setMuted(muted: boolean): void {
    this.muted = muted;
    this.send(muteFrame(muted));
    this.handlers.action({ type: "mute", muted });
  }

  close(): void {
    this.closed = true;
    this.socket?.close();
    this.socket = null;
    this.player?.stop();
    this.stopStream();
    void this.ctx?.close();
    this.ctx = null;
  }

  private open(): void {
    const socket = new WebSocket(voiceUrl(this.sessionId));
    socket.binaryType = "arraybuffer";
    this.socket = socket;
    socket.onmessage = (message: MessageEvent<unknown>) => {
      if (message.data instanceof ArrayBuffer) {
        this.player?.push(pcm16ToFloat(message.data));
      } else if (typeof message.data === "string") {
        this.frame(message.data);
      }
    };
    socket.onclose = (event) => {
      if (this.closed) return;
      this.player?.stop();
      this.handlers.action({
        type: "closed",
        reason:
          event.code === SPEND_CAP_CLOSE
            ? event.reason
            : "The voice connection closed, so type your answers instead.",
      });
    };
  }

  private frame(text: string): void {
    let frame: VoiceFrame;
    try {
      frame = decodeVoiceFrame(text);
    } catch {
      return; // a frame out of contract is ignored, as the server ignores the browser's
    }
    switch (frame.type) {
      case "say":
        this.player?.begin(frame.utterance_id, frame.kind);
        this.handlers.action(frame);
        return;
      case "stop":
        this.player?.stop(frame.utterance_id);
        this.handlers.action(frame);
        return;
      case "event":
        this.handlers.event(frame.event);
        return;
      case "state":
        this.handlers.state(frame.state);
        return;
      case "fallback":
        this.player?.stop();
        this.handlers.action(frame);
        return;
      case "ready":
      case "caption":
        this.handlers.action(frame);
        return;
    }
  }

  private heard(frame: CapturedFrame): void {
    const playing = this.player?.playing() ?? null;
    if (playing !== null && !this.muted && this.talkOver.feed(frame.level, FRAME_MS, playing)) {
      const played = this.player?.stop(playing.id) ?? playing.playedMs;
      this.send(talkedOverFrame(playing.id, played, this.talkOver.level));
      this.handlers.action({ type: "line_ended", utterance_id: playing.id });
    }
    if (!this.muted) {
      this.send(frame.pcm);
      this.handlers.action({ type: "level", level: frame.level });
    }
  }

  private send(data: string | ArrayBuffer): void {
    if (this.socket?.readyState === WebSocket.OPEN) this.socket.send(data);
  }

  private stopStream(): void {
    for (const track of this.stream?.getTracks() ?? []) track.stop();
    this.stream = null;
  }
}
