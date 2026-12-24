import { describe, expect, it } from "vitest";

import { codingProblem, designProblem } from "../test/fixtures";
import { ROUND_TYPES, roundTypeOf } from "./roundTypes";

describe("round types", () => {
  it("has an entry for each interview type the server sends", () => {
    expect(Object.keys(ROUND_TYPES).sort()).toEqual([
      "behavioural",
      "case",
      "coding",
      "design",
      "sql",
    ]);
  });

  it("gives coding the editor and design the board", () => {
    expect(roundTypeOf(codingProblem)).toMatchObject({ editor: true, board: false });
    expect(roundTypeOf(designProblem)).toMatchObject({ editor: false, board: true });
  });

  it("gives a case round the board and no editor", () => {
    expect(roundTypeOf({ interview_type: "case" })).toEqual({
      label: "Case interview",
      editor: false,
      board: true,
      language: null,
    });
  });

  it("gives a behavioural round neither the editor nor the board", () => {
    expect(roundTypeOf({ interview_type: "behavioural" })).toEqual({
      label: "Behavioural interview",
      editor: false,
      board: false,
      language: null,
    });
  });

  it("gives an SQL round the editor in SQL, and coding the editor in Python", () => {
    expect(roundTypeOf({ interview_type: "sql" })).toEqual({
      label: "SQL interview",
      editor: true,
      board: false,
      language: "sql",
    });
    expect(roundTypeOf(codingProblem).language).toBe("python");
  });

  it("names each type as the problem list shows it", () => {
    expect(roundTypeOf(codingProblem).label).toBe("Coding interview");
    expect(roundTypeOf(designProblem).label).toBe("System design interview");
  });
});
