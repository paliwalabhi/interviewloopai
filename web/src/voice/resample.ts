// Microphone audio down to what speech to text takes: 16 kHz mono signed 16-bit (docs/api.md).

export const TARGET_RATE = 16_000;
/** 100 ms at 16 kHz: one binary frame on the voice socket. */
export const FRAME_SAMPLES = 1_600;

function toInt16(sample: number): number {
  return Math.max(-32768, Math.min(32767, Math.round(sample * 32767)));
}

/**
 * Averages each run of input samples into one output sample, keeping the fraction left over from
 * one chunk for the next, so the count stays right over many small chunks.
 */
export class Resampler {
  private readonly ratio: number;
  private carry: number[] = [];
  private position = 0;

  constructor(inputRate: number) {
    if (inputRate < TARGET_RATE) throw new Error(`cannot resample up from ${inputRate} Hz`);
    this.ratio = inputRate / TARGET_RATE;
  }

  push(input: Float32Array): Int16Array {
    const samples = this.carry.length > 0 ? [...this.carry, ...input] : Array.from(input);
    const out: number[] = [];
    let start = this.position;
    while (start + this.ratio <= samples.length) {
      const end = start + this.ratio;
      let sum = 0;
      let count = 0;
      for (let i = Math.floor(start); i < Math.ceil(end) && i < samples.length; i += 1) {
        sum += samples[i] ?? 0;
        count += 1;
      }
      out.push(toInt16(count > 0 ? sum / count : 0));
      start = end;
    }
    const keepFrom = Math.floor(start);
    this.carry = samples.slice(keepFrom);
    this.position = start - keepFrom;
    return Int16Array.from(out);
  }
}

/** Collects samples and hands them out in frames of exactly `FRAME_SAMPLES`. */
export class FrameBuffer {
  private pending: Int16Array<ArrayBuffer> = new Int16Array(0);

  push(samples: Int16Array): Int16Array<ArrayBuffer>[] {
    const joined = new Int16Array(this.pending.length + samples.length);
    joined.set(this.pending);
    joined.set(samples, this.pending.length);
    const frames: Int16Array<ArrayBuffer>[] = [];
    let offset = 0;
    while (offset + FRAME_SAMPLES <= joined.length) {
      frames.push(joined.slice(offset, offset + FRAME_SAMPLES));
      offset += FRAME_SAMPLES;
    }
    this.pending = joined.slice(offset);
    return frames;
  }
}
