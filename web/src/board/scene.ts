// The drawing as the server stores it: Excalidraw's own file format, so the evaluator's Q12a
// function and Excalidraw itself can both read a saved scene.

import type { LogEvent } from "../api/schemas";

/** The server refuses a scene over this many bytes (docs/api.md, `DiagramIn`). */
export const MAX_SCENE_BYTES = 1_000_000;

/** The parts of an Excalidraw element this module reads. The rest is kept as it is. */
export interface ElementLike {
  readonly id: string;
  readonly version: number;
  readonly isDeleted?: boolean;
}

type Json = null | boolean | number | string | readonly Json[] | JsonRecord;
interface JsonRecord {
  readonly [key: string]: Json;
}

export type Scene = Record<string, unknown>;

/** The scene to save: the elements still on the board, in Excalidraw's file format. */
export function toScene(elements: readonly ElementLike[], viewBackgroundColor: string): Scene {
  return {
    type: "excalidraw",
    version: 2,
    source: "interviewloop",
    elements: elements.filter((e) => e.isDeleted !== true),
    appState: { viewBackgroundColor },
    files: {},
  };
}

/** What changes exactly when the drawing changes. Excalidraw raises an element's version on each
 * edit, and also reports changes that touch no element, such as a selection or a scroll. */
export function sceneKey(elements: readonly ElementLike[]): string {
  return elements
    .filter((e) => e.isDeleted !== true)
    .map((e) => `${e.id}:${String(e.version)}`)
    .join(",");
}

/** The length of a string in Python's `json.dumps`: ASCII only, other characters as \uXXXX. */
function stringBytes(text: string): number {
  let n = 0;
  for (const ch of JSON.stringify(text)) n += ch.charCodeAt(0) < 0x80 ? 1 : 6 * ch.length;
  return n;
}

function jsonBytes(value: Json): number {
  if (value === null) return 4;
  if (typeof value === "boolean") return value ? 4 : 5;
  if (typeof value === "number") return JSON.stringify(value).length;
  if (typeof value === "string") return stringBytes(value);
  if (Array.isArray(value)) {
    const items = value as readonly Json[];
    let n = 0;
    for (const v of items) n += jsonBytes(v);
    // "[" + items joined by ", " + "]"
    return 2 + n + 2 * Math.max(0, items.length - 1);
  }
  const entries = Object.entries(value as JsonRecord);
  let n = 0;
  for (const [k, v] of entries) n += stringBytes(k) + 2 + jsonBytes(v);
  // "{" + "key": value joined by ", " + "}"
  return 2 + n + 2 * Math.max(0, entries.length - 1);
}

/**
 * The size the server measures: the bytes of Python's `json.dumps(scene)`, which puts a space
 * after each `,` and `:` and escapes every non-ASCII character. A scene from `JSON.parse` or
 * from Excalidraw holds only JSON values, so it is measured as JSON.
 */
export function sceneBytes(scene: Scene): number {
  return jsonBytes(JSON.parse(JSON.stringify(scene)) as Json);
}

/** The last drawing in the log, so a reload opens the board where the candidate left it. */
export function latestScene(events: readonly LogEvent[]): Scene | null {
  for (let i = events.length - 1; i >= 0; i--) {
    const e = events[i];
    if (e?.event.kind === "diagram") return e.event.scene;
  }
  return null;
}
