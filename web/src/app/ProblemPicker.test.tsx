import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { Role } from "../api/schemas";
import { codingProblem, designProblem } from "../test/fixtures";
import { groupByRole, RoleHeading } from "./ProblemPicker";

const role: Role = {
  id: "ai-engineering",
  title: "Senior Software Engineer (AI engineering)",
  rounds: [
    { name: "Coding", problem_id: codingProblem.id },
    { name: "System design", problem_id: designProblem.id },
  ],
};

describe("groupByRole", () => {
  it("puts each problem under its role, in the role's order of rounds", () => {
    const groups = groupByRole([designProblem, codingProblem], [role]);
    expect(groups).toEqual([
      {
        role,
        rounds: [
          { name: "Coding", problem: codingProblem },
          { name: "System design", problem: designProblem },
        ],
      },
    ]);
  });

  it("keeps problems that no role names in one group with no role", () => {
    const groups = groupByRole([designProblem, codingProblem], []);
    expect(groups).toEqual([
      {
        role: null,
        rounds: [
          { name: null, problem: designProblem },
          { name: null, problem: codingProblem },
        ],
      },
    ]);
  });

  it("leaves out a round whose problem the server did not send", () => {
    const groups = groupByRole([codingProblem], [role]);
    expect(groups[0]?.rounds.map((r) => r.problem.id)).toEqual([codingProblem.id]);
  });
});

describe("RoleHeading", () => {
  it("names the role", () => {
    expect(renderToStaticMarkup(<RoleHeading role={role} />)).toBe(
      "<h2>Senior Software Engineer (AI engineering)</h2>",
    );
  });

  it("is empty for problems with no role", () => {
    expect(renderToStaticMarkup(<RoleHeading role={null} />)).toBe("");
  });
});
