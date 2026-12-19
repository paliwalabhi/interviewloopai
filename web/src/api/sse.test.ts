import { describe, expect, it } from "vitest";

import { DecodeError } from "./decode";
import { EventStreamParser, toFrame } from "./sse";

describe("EventStreamParser", () => {
  it("reads events split across chunks at any point", () => {
    const text =
      'event: delta\ndata: {"type": "delta", "text": "Go "}\n\nevent: delta\ndata: {"type": "delta", "text": "on."}\n\n';
    for (let cut = 0; cut <= text.length; cut++) {
      const parser = new EventStreamParser();
      const events = [
        ...parser.push(text.slice(0, cut)),
        ...parser.push(text.slice(cut)),
        ...parser.end(),
      ];
      expect(events.map((e) => e.event)).toEqual(["delta", "delta"]);
    }
  });

  it("accepts CRLF line ends and comment lines", () => {
    const parser = new EventStreamParser();
    const events = parser.push(": keep alive\r\nevent: done\r\ndata: {}\r\n\r\n");
    expect(events).toEqual([{ event: "done", data: "{}" }]);
  });

  it("joins several data lines", () => {
    const parser = new EventStreamParser();
    expect(parser.push("data: a\ndata: b\n\n")).toEqual([{ event: "message", data: "a\nb" }]);
  });

  it("returns a last event that has no blank line after it", () => {
    const parser = new EventStreamParser();
    expect(parser.push("event: done\ndata: {}")).toEqual([]);
    expect(parser.end()).toEqual([{ event: "done", data: "{}" }]);
  });
});

describe("toFrame", () => {
  it("checks the frame", () => {
    expect(toFrame({ event: "delta", data: '{"type": "delta", "text": "x"}' })).toEqual({
      type: "delta",
      text: "x",
    });
  });

  it("refuses a frame whose type is not the event name", () => {
    expect(() => toFrame({ event: "done", data: '{"type": "delta", "text": "x"}' })).toThrow(
      DecodeError,
    );
  });

  it("refuses data that is not JSON", () => {
    expect(() => toFrame({ event: "delta", data: "{" })).toThrow(DecodeError);
  });
});
