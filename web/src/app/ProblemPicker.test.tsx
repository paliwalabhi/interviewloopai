import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { Role } from "../api/schemas";
import { codingProblem, designProblem } from "../test/fixtures";
import {
  AllRounds,
  Chosen,
  groupByRole,
  LevelStep,
  OptionsStep,
  OTHER_ROLE,
  type RoleGroup,
  RoleStep,
  stepFor,
} from "./ProblemPicker";

const role: Role = {
  id: "ai-engineering",
  title: "Senior Software Engineer (AI engineering)",
  levels: ["senior"],
  rounds: [
    { name: "Coding", problem_id: codingProblem.id },
    { name: "System design", problem_id: designProblem.id },
  ],
};

const analyst: Role = {
  id: "data-analyst",
  title: "Data Analyst",
  levels: ["mid", "senior"],
  rounds: [{ name: "Coding", problem_id: codingProblem.id }],
};

const nothing = (): undefined => undefined;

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

describe("stepFor", () => {
  const groups = groupByRole([codingProblem, designProblem], [role, analyst]);
  const [ai, data] = groups;
  if (!ai || !data) throw new Error("fixture");

  it("asks for a role first", () => {
    expect(stepFor(groups, { role: null, level: null })).toEqual({ kind: "role" });
  });

  it("asks for a role again when the chosen one is not there", () => {
    expect(stepFor(groups, { role: "product-manager", level: "mid" })).toEqual({ kind: "role" });
  });

  it("asks for a level once a role with several is chosen", () => {
    expect(stepFor(groups, { role: "data-analyst", level: null })).toEqual({
      kind: "level",
      group: data,
      levels: ["mid", "senior"],
    });
  });

  it("shows the interviews once the role and a level it offers are chosen", () => {
    expect(stepFor(groups, { role: "data-analyst", level: "mid" })).toEqual({
      kind: "options",
      group: data,
      level: "mid",
      levels: ["mid", "senior"],
    });
  });

  it("skips the level for a role with one, and uses that level", () => {
    expect(stepFor(groups, { role: "ai-engineering", level: null })).toEqual({
      kind: "options",
      group: ai,
      level: "senior",
      levels: ["senior"],
    });
  });

  it("uses a role's only level in place of one it does not offer", () => {
    expect(stepFor(groups, { role: "ai-engineering", level: "mid" })).toMatchObject({
      kind: "options",
      level: "senior",
    });
  });

  it("offers the interviews no role names as one more choice, at senior", () => {
    const loose = groupByRole([codingProblem], []);
    expect(stepFor(loose, { role: OTHER_ROLE, level: null })).toMatchObject({
      kind: "options",
      level: "senior",
    });
  });

  it("asks for a role again when the chosen one has no interviews", () => {
    const empty = groupByRole([], [role]);
    expect(stepFor(empty, { role: "ai-engineering", level: null })).toEqual({ kind: "role" });
  });
});

describe("RoleStep", () => {
  const html = (groups: RoleGroup[]): string =>
    renderToStaticMarkup(<RoleStep groups={groups} onChoose={nothing} />);

  it("offers each role once, with its rounds and levels", () => {
    const shown = html(groupByRole([codingProblem, designProblem], [role, analyst]));
    expect(shown.match(/<button/g)).toHaveLength(2);
    expect(shown).toContain(">Senior Software Engineer (AI engineering)</button>");
    expect(shown).toContain("2 rounds, Senior");
    expect(shown).toContain(">Data Analyst</button>");
    expect(shown).toContain("1 round, Mid-level or Senior");
    // The rounds themselves wait for the last step.
    expect(shown).not.toContain(codingProblem.title);
    expect(shown).not.toContain("Start");
  });

  it("describes each role's button with its rounds and levels", () => {
    const shown = html(groupByRole([codingProblem], [analyst]));
    const described = /aria-describedby="([^"]+)"/.exec(shown)?.[1];
    expect(described).toBeDefined();
    expect(shown).toContain(`id="${described ?? ""}">1 round, Mid-level or Senior`);
  });

  it("names the interviews that no role names as one more choice", () => {
    expect(html(groupByRole([codingProblem], []))).toContain(">Other interviews</button>");
  });

  it("leaves out a role with no interviews", () => {
    expect(html(groupByRole([], [role]))).not.toContain(role.title);
  });
});

describe("LevelStep", () => {
  it("offers each level as a button", () => {
    const shown = renderToStaticMarkup(<LevelStep levels={["mid", "senior"]} onChoose={nothing} />);
    expect(shown).toContain(">Mid-level</button>");
    expect(shown).toContain(">Senior</button>");
  });
});

describe("Chosen", () => {
  const [data] = groupByRole([codingProblem], [analyst]);
  if (!data) throw new Error("fixture");
  const html = (level: "mid" | "senior" | null, levels: Role["levels"]): string =>
    renderToStaticMarkup(
      <Chosen
        group={data}
        level={level}
        levels={levels}
        onChangeRole={nothing}
        onChangeLevel={nothing}
      />,
    );

  it("shows the chosen role and level, each with a way back to its step", () => {
    const shown = html("mid", ["mid", "senior"]);
    expect(shown).toContain('aria-label="Your choices"');
    expect(shown).toContain("Data Analyst");
    expect(shown).toContain("Mid-level");
    expect(shown).toContain(">Change role</button>");
    expect(shown).toContain(">Change level</button>");
  });

  it("shows only the role while the level is still to choose", () => {
    const shown = html(null, ["mid", "senior"]);
    expect(shown).toContain(">Change role</button>");
    expect(shown).not.toContain("Change level");
  });

  it("says when a role has only one level, with nothing to change", () => {
    const shown = html("senior", ["senior"]);
    expect(shown).toContain("Senior, the only level for this role");
    expect(shown).not.toContain("Change level");
  });
});

describe("OptionsStep", () => {
  const [group] = groupByRole([codingProblem, designProblem], [role]);
  if (!group) throw new Error("fixture");

  it("lists each round with a typed and a spoken start, then all rounds as one", () => {
    const shown = renderToStaticMarkup(
      <OptionsStep
        group={group}
        starting={null}
        notice={null}
        onStart={nothing}
        onNotice={nothing}
      />,
    );
    expect(shown).toContain(codingProblem.title);
    expect(shown).toContain(designProblem.title);
    expect(shown.match(/>Start<\/button>/g)).toHaveLength(2);
    expect(shown.match(/>Spoken interview<\/button>/g)).toHaveLength(2);
    expect(shown).toContain("Start all rounds");
    expect(shown.indexOf(designProblem.title)).toBeLessThan(shown.indexOf("Start all rounds"));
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
