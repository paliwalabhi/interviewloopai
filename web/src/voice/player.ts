// Plays the interviewer's lines: 24 kHz audio in chunks, scheduled back to back.

export const SPEAK_RATE = 24_000;
/** After the last chunk has played, this much quiet means the line is over. */
export const END_GAP_MS = 250;

interface Line {
  id: number;
  kind: string;
  startedAt: number | null;
  scheduledUntil: number;
  sources: AudioBufferSourceNode[];
  timer: ReturnType<typeof setTimeout> | null;
}

export class Player {
  private readonly ctx: AudioContext;
  private readonly onDone: (id: number, playedMs: number) => void;
  private line: Line | null = null;

  constructor(ctx: AudioContext, onDone: (id: number, playedMs: number) => void) {
    this.ctx = ctx;
    this.onDone = onDone;
  }

  /** A new line. Any line still playing is cut off. */
  begin(id: number, kind: string): void {
    this.silence();
    this.line = { id, kind, startedAt: null, scheduledUntil: 0, sources: [], timer: null };
    performance.mark(`voice-say-${id}`);
  }

  push(samples: Float32Array<ArrayBuffer>): void {
    const line = this.line;
    if (line === null || samples.length === 0) return;
    const buffer = this.ctx.createBuffer(1, samples.length, SPEAK_RATE);
    buffer.copyToChannel(samples, 0);
    const source = this.ctx.createBufferSource();
    source.buffer = buffer;
    source.connect(this.ctx.destination);
    const at = Math.max(this.ctx.currentTime, line.scheduledUntil);
    if (line.startedAt === null) {
      line.startedAt = at;
      performance.mark(`voice-play-${line.id}`);
    }
    source.start(at);
    line.scheduledUntil = at + buffer.duration;
    line.sources.push(source);
    if (line.timer !== null) clearTimeout(line.timer);
    line.timer = null;
    source.onended = () => {
      this.checkEnded(line);
    };
  }

  /** The line playing now, with how much of it has played. */
  playing(): { id: number; kind: string; playedMs: number } | null {
    const line = this.line;
    if (line === null) return null;
    return { id: line.id, kind: line.kind, playedMs: this.playedMs(line) };
  }

  /** Stops the line now. Returns how much of it played, or null when none was playing. */
  stop(id?: number): number | null {
    const line = this.line;
    if (line === null || (id !== undefined && line.id !== id)) return null;
    const played = this.playedMs(line);
    this.silence();
    return played;
  }

  private playedMs(line: Line): number {
    if (line.startedAt === null) return 0;
    const now = Math.min(this.ctx.currentTime, line.scheduledUntil);
    return Math.max(0, (now - line.startedAt) * 1000);
  }

  private checkEnded(line: Line): void {
    if (this.line !== line || this.ctx.currentTime + 0.001 < line.scheduledUntil) return;
    line.timer = setTimeout(() => {
      if (this.line !== line || this.ctx.currentTime + 0.001 < line.scheduledUntil) return;
      const played = this.playedMs(line);
      this.line = null;
      this.onDone(line.id, played);
    }, END_GAP_MS);
  }

  private silence(): void {
    const line = this.line;
    if (line === null) return;
    if (line.timer !== null) clearTimeout(line.timer);
    for (const s of line.sources) {
      s.onended = null;
      try {
        s.stop();
      } catch {
        // A source that has not started yet cannot be stopped twice.
      }
    }
    this.line = null;
  }
}
