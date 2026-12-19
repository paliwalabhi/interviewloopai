// Reads the reply stream: server-sent events whose name is the frame's type and whose data is
// the frame as JSON. Chunks can split a line or an event anywhere.

import { DecodeError, decode } from "./decode";
import { type Frame, frameDecoder } from "./schemas";

export interface RawEvent {
  event: string;
  data: string;
}

/** Splits text into events as it arrives. Call `push` with each chunk, then `end`. */
export class EventStreamParser {
  private buffer = "";
  private event = "";
  private data: string[] = [];

  push(chunk: string): RawEvent[] {
    this.buffer += chunk;
    const out: RawEvent[] = [];
    for (;;) {
      const newline = this.buffer.search(/\r\n|\r|\n/);
      if (newline < 0) break;
      const line = this.buffer.slice(0, newline);
      const width = this.buffer.startsWith("\r\n", newline) ? 2 : 1;
      // A lone \r at the end of the buffer may be the start of \r\n: wait for more.
      if (this.buffer[newline] === "\r" && width === 1 && newline === this.buffer.length - 1) break;
      this.buffer = this.buffer.slice(newline + width);
      const raw = this.line(line);
      if (raw) out.push(raw);
    }
    return out;
  }

  end(): RawEvent[] {
    const out = this.buffer ? this.push("\n") : [];
    const last = this.line("");
    return last ? [...out, last] : out;
  }

  private line(line: string): RawEvent | null {
    if (line === "") {
      if (this.data.length === 0) {
        this.event = "";
        return null;
      }
      const raw = { event: this.event || "message", data: this.data.join("\n") };
      this.event = "";
      this.data = [];
      return raw;
    }
    if (line.startsWith(":")) return null;
    const colon = line.indexOf(":");
    const field = colon < 0 ? line : line.slice(0, colon);
    let value = colon < 0 ? "" : line.slice(colon + 1);
    if (value.startsWith(" ")) value = value.slice(1);
    if (field === "event") this.event = value;
    else if (field === "data") this.data.push(value);
    return null;
  }
}

/** Parses one event into a checked frame. The event name must equal the frame's type. */
export function toFrame(raw: RawEvent): Frame {
  let json: unknown;
  try {
    json = JSON.parse(raw.data);
  } catch {
    throw new DecodeError("data", "JSON");
  }
  const frame = decode(frameDecoder, json);
  if (frame.type !== raw.event) throw new DecodeError("event", `the name ${frame.type}`);
  return frame;
}
