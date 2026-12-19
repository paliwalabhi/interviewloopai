import { describe, expect, it } from "vitest";

import { makeState } from "../test/fixtures";
import { NUDGE_MS, nudgeDue } from "./nudge";

describe("nudgeDue", () => {
  it("nudges while the interview is open and the candidate is not sending a turn", () => {
    expect(nudgeDue(makeState(), false)).toBe(true);
  });

  it("does not nudge while a turn is sending, an offer is open, or after the end", () => {
    expect(nudgeDue(makeState(), true)).toBe(false);
    expect(nudgeDue(makeState({ hint_offer_open: true }), false)).toBe(false);
    expect(nudgeDue(makeState({ ended: true }), false)).toBe(false);
    expect(nudgeDue(null, false)).toBe(false);
  });

  it("nudges every 10 seconds, as docs/api.md suggests", () => {
    expect(NUDGE_MS).toBe(10_000);
  });
});
