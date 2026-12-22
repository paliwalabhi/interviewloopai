// When the candidate talks over the interviewer, the browser stops the line (docs/voice.md).

/** A microphone level above this counts as speech. Echo cancellation keeps the speaker below it. */
export const SPEECH_LEVEL = 0.02;
/** Speech over a line for this long stops it. */
export const TALK_OVER_MS = 300;
/** A cut-in holds the floor this long. */
export const CUT_IN_GRACE_MS = 3_000;

export function rms(samples: Float32Array): number {
  if (samples.length === 0) return 0;
  let sum = 0;
  for (const s of samples) sum += s * s;
  return Math.sqrt(sum / samples.length);
}

export interface Playing {
  kind: string;
  /** How much of the line has played. */
  playedMs: number;
}

export class TalkOver {
  private spokenMs = 0;
  /** The loudest level in the sound counted so far, or that last stopped a line. */
  level = 0;

  /** Feeds one frame of microphone level. True means stop the line now. */
  feed(level: number, frameMs: number, line: Playing | null): boolean {
    if (line === null || level < SPEECH_LEVEL) {
      this.spokenMs = 0;
      return false;
    }
    if (line.kind === "cut_in" && line.playedMs < CUT_IN_GRACE_MS) {
      this.spokenMs = 0;
      return false;
    }
    this.level = this.spokenMs === 0 ? level : Math.max(this.level, level);
    this.spokenMs += frameMs;
    if (this.spokenMs >= TALK_OVER_MS) {
      this.spokenMs = 0;
      return true;
    }
    return false;
  }
}
