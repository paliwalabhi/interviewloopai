import { useEffect, useId, useRef, useState } from "react";

import { ApiError, type ApiClient } from "../api/client";
import type { JobLevel, Problem, Role } from "../api/schemas";
import { LEVEL_NAMES } from "./levels";
import { roundTypeOf } from "./roundTypes";
import { type Pick, pickFrom, withPick } from "./url";

/** The problems of one role, in the role's order. `role` is null for problems no role names. */
export interface RoleGroup {
  role: Role | null;
  rounds: { name: string | null; problem: Problem }[];
}

/** Group the problems under their roles. A round whose problem was not sent is left out, and
 * problems that no role names go in one last group with no role. */
export function groupByRole(problems: Problem[], roles: Role[]): RoleGroup[] {
  const byId = new Map(problems.map((p) => [p.id, p]));
  const named = new Set<string>();
  const groups: RoleGroup[] = [];
  for (const role of roles) {
    const rounds = [];
    for (const round of role.rounds) {
      const problem = byId.get(round.problem_id);
      if (problem === undefined) continue;
      named.add(problem.id);
      rounds.push({ name: round.name, problem });
    }
    groups.push({ role, rounds });
  }
  const rest = problems.filter((p) => !named.has(p.id));
  if (rest.length > 0)
    groups.push({ role: null, rounds: rest.map((p) => ({ name: null, problem: p })) });
  return groups;
}

/** The role id in the address for the problems that no role names. No role id starts with `_`. */
export const OTHER_ROLE = "_other";

function keyOf(group: RoleGroup): string {
  return group.role?.id ?? OTHER_ROLE;
}

function titleOf(group: RoleGroup): string {
  return group.role?.title ?? "Other interviews";
}

/** The levels a group can be practised at. Problems with no role are senior. */
function levelsOf(group: RoleGroup): JobLevel[] {
  const levels = group.role?.levels ?? [];
  return levels.length > 0 ? [...levels] : ["senior"];
}

/** Where the first page is: choosing a role, then a level, then an interview. */
export type Step =
  | { kind: "role" }
  | { kind: "level"; group: RoleGroup; levels: JobLevel[] }
  | { kind: "options"; group: RoleGroup; level: JobLevel; levels: JobLevel[] };

/** The step for the choices so far. A role that is not there, or has no interviews, asks for a
 * role again. A role with one level skips the level step. */
export function stepFor(groups: RoleGroup[], pick: Pick): Step {
  const group = groups.find((g) => keyOf(g) === pick.role && g.rounds.length > 0);
  if (group === undefined) return { kind: "role" };
  const levels = levelsOf(group);
  if (pick.level !== null && levels.includes(pick.level))
    return { kind: "options", group, level: pick.level, levels };
  const [only] = levels;
  if (levels.length === 1 && only !== undefined)
    return { kind: "options", group, level: only, levels };
  return { kind: "level", group, levels };
}

const HEADINGS: Record<Step["kind"], string> = {
  role: "Choose a role",
  level: "Choose your level",
  options: "Choose an interview",
};

function minutesOf(problem: Problem): number {
  return problem.stages.reduce((sum, s) => sum + s.minutes, 0);
}

/** The first step: one button for each role that has interviews. */
export function RoleStep({
  groups,
  onChoose,
}: {
  groups: RoleGroup[];
  onChoose: (role: string) => void;
}) {
  return (
    <ul className="choices">
      {groups
        .filter((g) => g.rounds.length > 0)
        .map((group) => (
          <RoleChoice key={keyOf(group)} group={group} onChoose={onChoose} />
        ))}
    </ul>
  );
}

function RoleChoice({ group, onChoose }: { group: RoleGroup; onChoose: (role: string) => void }) {
  const described = useId();
  const count = group.rounds.length;
  const levels = levelsOf(group)
    .map((l) => LEVEL_NAMES[l])
    .join(" or ");
  return (
    <li className="choice">
      <button
        type="button"
        aria-describedby={described}
        onClick={() => {
          onChoose(keyOf(group));
        }}
      >
        {titleOf(group)}
      </button>
      <p className="problem-meta" id={described}>
        {count} {count === 1 ? "round" : "rounds"}, {levels}
      </p>
    </li>
  );
}

/** The second step, for a role with more than one level. */
export function LevelStep({
  levels,
  onChoose,
}: {
  levels: JobLevel[];
  onChoose: (level: JobLevel) => void;
}) {
  return (
    <ul className="choices">
      {levels.map((level) => (
        <li key={level} className="choice">
          <button
            type="button"
            onClick={() => {
              onChoose(level);
            }}
          >
            {LEVEL_NAMES[level]}
          </button>
        </li>
      ))}
    </ul>
  );
}

/** What has been chosen so far, each with a way back to its step. `level` is null while the
 * level is still to choose. */
export function Chosen({
  group,
  level,
  levels,
  onChangeRole,
  onChangeLevel,
}: {
  group: RoleGroup;
  level: JobLevel | null;
  levels: JobLevel[];
  onChangeRole: () => void;
  onChangeLevel: () => void;
}) {
  return (
    <nav className="chosen" aria-label="Your choices">
      <p>
        Role: <strong>{titleOf(group)}</strong>{" "}
        <button type="button" className="link-button" onClick={onChangeRole}>
          Change role
        </button>
      </p>
      {level !== null && (
        <p>
          Level:{" "}
          {levels.length > 1 ? (
            <>
              <strong>{LEVEL_NAMES[level]}</strong>{" "}
              <button type="button" className="link-button" onClick={onChangeLevel}>
                Change level
              </button>
            </>
          ) : (
            <strong>{LEVEL_NAMES[level]}, the only level for this role</strong>
          )}
        </p>
      )}
    </nav>
  );
}

/** The last step: the role's rounds, each typed or spoken, and all of them as one interview.
 * `starting` is the problem id, or the all-rounds key, of the interview being started, and
 * `notice` the problem whose spoken-interview notice is open. */
export function OptionsStep({
  group,
  starting,
  notice,
  onStart,
  onNotice,
}: {
  group: RoleGroup;
  starting: string | null;
  notice: string | null;
  onStart: (id: string | readonly string[], mode: "text" | "voice") => void;
  onNotice: (problemId: string | null) => void;
}) {
  return (
    <>
      <ul className="problems">
        {group.rounds.map(({ name, problem: p }) => (
          <li key={p.id} className="problem">
            {name !== null && <p className="round-name">{name}</p>}
            <h3>{p.title}</h3>
            <p className="problem-meta">
              {roundTypeOf(p).label}, {minutesOf(p)} minutes
            </p>
            <button
              type="button"
              disabled={starting !== null}
              onClick={() => {
                onStart(p.id, "text");
              }}
            >
              {starting === p.id ? "Starting" : "Start"}
            </button>{" "}
            <button
              type="button"
              disabled={starting !== null}
              aria-expanded={notice === p.id}
              onClick={() => {
                onNotice(notice === p.id ? null : p.id);
              }}
            >
              Spoken interview
            </button>
            {notice === p.id && (
              <VoiceNotice
                onBegin={() => {
                  onStart(p.id, "voice");
                }}
              />
            )}
          </li>
        ))}
      </ul>
      {group.role && (
        <AllRounds
          group={group}
          starting={starting}
          onStart={(ids) => {
            onStart(ids, "text");
          }}
        />
      )}
    </>
  );
}

export function ProblemPicker({
  client,
  onStarted,
}: {
  client: ApiClient;
  onStarted: (sessionId: string) => void;
}) {
  const [groups, setGroups] = useState<RoleGroup[] | null>(null);
  const [pick, setPick] = useState<Pick>(() => pickFrom(window.location.search));
  const [error, setError] = useState<string | null>(null);
  const [starting, setStarting] = useState<string | null>(null);
  // The problem whose voice notice is open.
  const [notice, setNotice] = useState<string | null>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  // Focus moves to a step's heading when the candidate moves between steps, not on first load.
  const moved = useRef(false);

  useEffect(() => {
    let cancelled = false;
    Promise.all([client.problems(), client.roles()]).then(
      ([problems, roles]) => {
        if (!cancelled) setGroups(groupByRole(problems, roles));
      },
      (err: unknown) => {
        if (!cancelled)
          setError(err instanceof ApiError ? err.message : "The interviews could not be loaded.");
      },
    );
    return () => {
      cancelled = true;
    };
  }, [client]);

  useEffect(() => {
    const onPop = (): void => {
      moved.current = true;
      setNotice(null);
      setPick(pickFrom(window.location.search));
    };
    window.addEventListener("popstate", onPop);
    return () => {
      window.removeEventListener("popstate", onPop);
    };
  }, []);

  const step = groups === null ? null : stepFor(groups, pick);
  const stepKey =
    step === null
      ? ""
      : step.kind === "role"
        ? "role"
        : `${step.kind}:${keyOf(step.group)}:${step.kind === "options" ? step.level : ""}`;

  useEffect(() => {
    if (moved.current) heading.current?.focus();
  }, [stepKey]);

  const choose = (next: Pick): void => {
    window.history.pushState(null, "", withPick(window.location.href, next));
    moved.current = true;
    setNotice(null);
    setPick(next);
  };

  /** `id` is one problem, or several asked one after another in one interview. */
  const start = async (
    id: string | readonly string[],
    group: RoleGroup,
    level: JobLevel,
    mode: "text" | "voice",
  ): Promise<void> => {
    setStarting(typeof id === "string" ? id : allRoundsKey(group.role));
    try {
      onStarted((await client.createSession(id, mode, level)).session_id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "The interview could not start.");
      setStarting(null);
    }
  };

  return (
    <main className="picker">
      <h1>InterviewLoop AI</h1>
      <p>Choose a role and a level, then an interview. Each one ends at its planned time.</p>
      <p>
        <a href="?view=history">Your interviews</a>
      </p>
      {error && <p role="alert">{error}</p>}
      {groups === null && !error && <p>Loading interviews</p>}
      {step !== null && (
        <section className="pick-step" aria-labelledby="pick-step-heading">
          {step.kind !== "role" && (
            <Chosen
              group={step.group}
              level={step.kind === "options" ? step.level : null}
              levels={step.levels}
              onChangeRole={() => {
                choose({ role: null, level: null });
              }}
              onChangeLevel={() => {
                choose({ role: keyOf(step.group), level: null });
              }}
            />
          )}
          <h2 id="pick-step-heading" ref={heading} tabIndex={-1}>
            {HEADINGS[step.kind]}
          </h2>
          {step.kind === "role" && (
            <RoleStep
              groups={groups ?? []}
              onChoose={(role) => {
                choose({ role, level: null });
              }}
            />
          )}
          {step.kind === "level" && (
            <LevelStep
              levels={step.levels}
              onChoose={(level) => {
                choose({ role: keyOf(step.group), level });
              }}
            />
          )}
          {step.kind === "options" && (
            <OptionsStep
              group={step.group}
              starting={starting}
              notice={notice}
              onStart={(id, mode) => void start(id, step.group, step.level, mode)}
              onNotice={setNotice}
            />
          )}
        </section>
      )}
    </main>
  );
}

/** One interview of every round of a role, one question after another. Shown for a role with
 * more than one round. */
export function AllRounds({
  group,
  starting,
  onStart,
}: {
  group: RoleGroup;
  starting: string | null;
  onStart: (problemIds: string[]) => void;
}) {
  if (group.rounds.length < 2) return null;
  const minutes = group.rounds.reduce((sum, r) => sum + minutesOf(r.problem), 0);
  return (
    <div className="all-rounds">
      <p className="problem-meta">
        All {group.rounds.length} rounds in one interview, one question after another, {minutes}{" "}
        minutes
      </p>
      <button
        type="button"
        disabled={starting !== null}
        onClick={() => {
          onStart(group.rounds.map((r) => r.problem.id));
        }}
      >
        {starting === allRoundsKey(group.role) ? "Starting" : "Start all rounds"}
      </button>
    </div>
  );
}

/** What `starting` holds while a role's all-rounds interview starts. */
function allRoundsKey(role: Role | null): string {
  return `all-rounds:${role?.id ?? ""}`;
}

/** Read before a spoken interview begins. */
function VoiceNotice({ onBegin }: { onBegin: () => void }) {
  return (
    <div className="voice-notice" role="region" aria-label="Before you speak">
      <p>
        The interviewer listens and talks. You speak, and you can still type. There is no button to
        press between answers.
      </p>
      <ul>
        <li>
          With a free Gemini key, Google uses your audio to improve its products, and people may
          listen to it.
        </li>
        <li>Use headphones, so the interviewer does not hear itself.</li>
        <li>This app does not store your audio.</li>
      </ul>
      <button type="button" onClick={onBegin}>
        Begin speaking
      </button>
    </div>
  );
}
