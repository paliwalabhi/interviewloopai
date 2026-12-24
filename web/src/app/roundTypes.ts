import type { Problem } from "../api/schemas";

/** What the page shows for each round type. The server's table is
 * src/interviewloop/content_format/round_types.py, and the two must name the same types. */
export interface RoundType {
  /** How the problem list names the round. */
  label: string;
  /** The code editor, the visible tests and the hidden test result. */
  editor: boolean;
  /** The diagram board. */
  board: boolean;
  /** The language of the editor and the code snapshots, or null for a round with no code. */
  language: "python" | "sql" | null;
}

export const ROUND_TYPES: Record<Problem["interview_type"], RoundType> = {
  coding: { label: "Coding interview", editor: true, board: false, language: "python" },
  design: { label: "System design interview", editor: false, board: true, language: null },
  case: { label: "Case interview", editor: false, board: true, language: null },
  behavioural: { label: "Behavioural interview", editor: false, board: false, language: null },
  sql: { label: "SQL interview", editor: true, board: false, language: "sql" },
};

export function roundTypeOf(problem: Pick<Problem, "interview_type">): RoundType {
  return ROUND_TYPES[problem.interview_type];
}
