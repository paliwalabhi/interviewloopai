import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { Role } from "../api/schemas";
import { codingProblem, designProblem } from "../test/fixtures";
import { AllRounds, groupByRole, LevelChoice, RoleHeading } from "./ProblemPicker";

const role: Role = {
  id: "ai-engineering",
  title: "Senior Software Engineer (AI engineering)",
  levels: ["senior"],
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

describe("LevelChoice", () => {
  const html = (levels: Role["levels"]): string =>
    renderToStaticMarkup(
      <LevelChoice
        role={{ ...role, levels }}
        chosen={levels[0] ?? "senior"}
        onChoose={() => undefined}
      />,
    );

  it("offers each level of a role with more than one", () => {
    const shown = html(["mid", "senior"]);
    expect(shown).toContain("Mid-level");
    expect(shown).toContain("Senior");
    expect(shown.match(/type="radio"/g)).toHaveLength(2);
  });

  it("shows nothing for a role with one level", () => {
    expect(html(["senior"])).toBe("");
  });
});

describe("AllRounds", () => {
  const [group] = groupByRole([codingProblem, designProblem], [role]);
  if (!group) throw new Error("fixture");

  it("offers every round of a role as one interview, with its total minutes", () => {
    const minutes = [codingProblem, designProblem]
      .flatMap((p) => p.stages)
      .reduce((sum, s) => sum + s.minutes, 0);
    const shown = renderToStaticMarkup(
      <AllRounds group={group} starting={null} onStart={() => undefined} />,
    );
    expect(shown).toContain("All 2 rounds in one interview");
    expect(shown).toContain(`${String(minutes)} minutes`);
    expect(shown).toContain("Start all rounds");
  });

  it("is not offered for a role with one round", () => {
    const one = { ...group, rounds: group.rounds.slice(0, 1) };
    expect(
      renderToStaticMarkup(<AllRounds group={one} starting={null} onStart={() => undefined} />),
    ).toBe("");
  });
});
