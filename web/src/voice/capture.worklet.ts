// Runs on the audio thread. Takes the microphone at the device's rate, brings it down to 16 kHz,
// and hands the page one 100 ms frame at a time with its loudness, for the talk-over check.

import { FrameBuffer, Resampler } from "./resample";

// The audio thread's globals, which the DOM types leave out.
declare const sampleRate: number;
declare function registerProcessor(name: string, processor: unknown): void;
declare class AudioWorkletProcessor {
  readonly port: MessagePort;
}

export interface CapturedFrame {
  /** 16 kHz mono signed 16-bit samples. */
  pcm: ArrayBuffer;
  /** Root mean square of the frame, from 0 to 1. */
  level: number;
}

class Capture extends AudioWorkletProcessor {
  private readonly resampler = new Resampler(sampleRate);
  private readonly frames = new FrameBuffer();

  process(inputs: Float32Array[][]): boolean {
    const channel = inputs[0]?.[0];
    if (channel === undefined) return true;
    for (const frame of this.frames.push(this.resampler.push(channel))) {
      let sum = 0;
      for (const s of frame) sum += (s / 32768) ** 2;
      const message: CapturedFrame = { pcm: frame.buffer, level: Math.sqrt(sum / frame.length) };
      this.port.postMessage(message, [frame.buffer]);
    }
    return true;
  }
}

registerProcessor("interviewloop-capture", Capture);
