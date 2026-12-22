import { describe, expect, it } from "vitest";

import type { LogEvent } from "../api/schemas";
import { latestScene, MAX_SCENE_BYTES, sceneBytes, sceneKey, toScene } from "./scene";

const rect = { id: "a", type: "rectangle", version: 3, isDeleted: false, x: 1, y: 2 };
const gone = { id: "b", type: "text", version: 5, isDeleted: true, text: "old" };

describe("toScene", () => {
  it("writes Excalidraw's file format and leaves out deleted elements", () => {
    expect(toScene([rect, gone], "#ffffff")).toEqual({
      type: "excalidraw",
      version: 2,
      source: "interviewloop",
      elements: [rect],
      appState: { viewBackgroundColor: "#ffffff" },
      files: {},
    });
  });
});

describe("sceneKey", () => {
  it("changes when an element changes and not when nothing does", () => {
    const key = sceneKey([rect, gone]);
    expect(sceneKey([{ ...rect }, { ...gone }])).toBe(key);
    expect(sceneKey([{ ...rect, version: 4 }, gone])).not.toBe(key);
    expect(sceneKey([rect])).toBe(key); // a deleted element is not part of the drawing
    expect(sceneKey([])).not.toBe(key);
  });
});

describe("sceneBytes", () => {
  it("counts the bytes the server counts, which is Python's json.dumps", () => {
    // json.dumps({"a": [1, "x"], "b": "é"}) is '{"a": [1, "x"], "b": "\\u00e9"}', 30 bytes.
    expect(sceneBytes({ a: [1, "x"], b: "é" })).toBe(30);
    // json.dumps({"t": "a\\"b\\n"}) is '{"t": "a\\\\"b\\\\n"}', 15 bytes. An emoji is two escapes.
    expect(sceneBytes({ t: 'a"b\n' })).toBe(15);
    expect(sceneBytes({ e: "😀" })).toBe(21);
    expect(sceneBytes({ n: null, t: true, f: false, x: 1.5, z: [] })).toBe(
      '{"n": null, "t": true, "f": false, "x": 1.5, "z": []}'.length,
    );
  });

  it("has the server's limit of 1 MB", () => {
    expect(MAX_SCENE_BYTES).toBe(1_000_000);
  });
});

describe("latestScene", () => {
  it("is the last drawing in the log, or null", () => {
    const at = (seq: number, scene: Record<string, unknown>): LogEvent => ({
      seq,
      event: { kind: "diagram", at_ms: seq, scene },
    });
    const turn: LogEvent = {
      seq: 3,
      event: {
        kind: "turn",
        at_ms: 3,
        speaker: "candidate",
        text: "hi",
        source: "typed",
        corrects: null,
      },
    };
    expect(latestScene([])).toBeNull();
    expect(latestScene([at(1, { n: 1 }), at(2, { n: 2 }), turn])).toEqual({ n: 2 });
  });
});
