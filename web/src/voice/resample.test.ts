import { describe, expect, it } from "vitest";

import { FRAME_SAMPLES, FrameBuffer, Resampler } from "./resample";

const FULL = 32767;

describe("Resampler", () => {
  it("turns 48 kHz into 16 kHz by averaging each three samples", () => {
    const out = new Resampler(48_000).push(Float32Array.from([0.3, 0.3, 0.3, -0.6, -0.6, -0.6]));
    expect(Array.from(out)).toEqual([Math.round(0.3 * FULL), Math.round(-0.6 * FULL)]);
  });

  it("keeps the count right at 44.1 kHz across many small chunks, as a worklet sends them", () => {
    const resampler = new Resampler(44_100);
    let total = 0;
    const seen = new Set<number>();
    for (let i = 0; i < 44_100 / 100; i += 1) {
      const out = resampler.push(new Float32Array(100).fill(0.5));
      total += out.length;
      for (const v of out) seen.add(v);
    }
    expect(Math.abs(total - 16_000)).toBeLessThanOrEqual(1);
    expect(seen).toEqual(new Set([Math.round(0.5 * FULL)]));
  });

  it("clips sound past full scale", () => {
    expect(Array.from(new Resampler(16_000).push(Float32Array.from([1.5, -1.5])))).toEqual([
      FULL,
      -32768,
    ]);
  });

  it("refuses a rate below 16 kHz", () => {
    expect(() => new Resampler(8_000)).toThrow();
  });
});

describe("FrameBuffer", () => {
  it("hands out frames of 100 ms and keeps the rest for the next", () => {
    expect(FRAME_SAMPLES).toBe(1600);
    const frames = new FrameBuffer();
    expect(frames.push(new Int16Array(1000))).toEqual([]);
    const out = frames.push(new Int16Array(2500).fill(7));
    expect(out.map((f) => f.length)).toEqual([1600, 1600]);
    expect(out[1]?.[0]).toBe(7);
    expect(out[0]?.[999]).toBe(0);
    expect(out[0]?.[1000]).toBe(7);
    expect(frames.push(new Int16Array(1300))).toHaveLength(1);
  });
});
