import { useEffect, useState } from "react";

import { ApiError, type ApiClient } from "../api/client";
import type { JobLevel, Problem, Role } from "../api/schemas";
import { LEVEL_NAMES } from "./levels";
import { roundTypeOf } from "./roundTypes";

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

/** The level a role starts on: senior when it offers it, or else its first. */
export function defaultLevel(role: Role | null): JobLevel {
  if (role === null || role.levels.includes("senior")) return "senior";
  return role.levels[0] ?? "senior";
}

/** A choice of job level, shown only for a role that offers more than one. */
export function LevelChoice({
  role,
  chosen,
  onChoose,
}: {
  role: Role;
  chosen: JobLevel;
  onChoose: (level: JobLevel) => void;
}) {
  if (role.levels.length < 2) return null;
  return (
    <fieldset className="level-choice">
      <legend>Level</legend>
      {role.levels.map((level) => (
        <label key={level}>
          <input
            type="radio"
            name={`level-${role.id}`}
            value={level}
            checked={chosen === level}
            onChange={() => {
              onChoose(level);
            }}
          />{" "}
          {LEVEL_NAMES[level]}
        </label>
      ))}
    </fieldset>
  );
}

export function RoleHeading({ role }: { role: Role | null }) {
  return role === null ? null : <h2>{role.title}</h2>;
}

export function ProblemPicker({
  client,
  onStarted,
}: {
  client: ApiClient;
  onStarted: (sessionId: string) => void;
}) {
  const [groups, setGroups] = useState<RoleGroup[] | null>(null);
  // The chosen job level of each role, by role id.
  const [levels, setLevels] = useState<Record<string, JobLevel>>({});
  const [error, setError] = useState<string | null>(null);
  const [starting, setStarting] = useState<string | null>(null);
  // The problem whose voice notice is open.
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    Promise.all([client.problems(), client.roles()]).then(
      ([problems, roles]) => {
        if (!cancelled) setGroups(groupByRole(problems, roles));
      },
      (err: unknown) => {
        if (!cancelled)
          setError(err instanceof ApiError ? err.message : "The problems could not be loaded.");
      },
    );
    return () => {
      cancelled = true;
    };
  }, [client]);

  const levelOf = (role: Role | null): JobLevel => (role && levels[role.id]) ?? defaultLevel(role);

  /** `id` is one problem, or several asked one after another in one interview. */
  const start = async (
    id: string | readonly string[],
    role: Role | null,
    mode: "text" | "voice" = "text",
  ): Promise<void> => {
    setStarting(typeof id === "string" ? id : allRoundsKey(role));
    try {
      onStarted((await client.createSession(id, mode, levelOf(role))).session_id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "The interview could not start.");
      setStarting(null);
    }
  };

  return (
    <main className="picker">
      <h1>InterviewLoop AI</h1>
      <p>Pick an interview. It ends at its planned time.</p>
      <p>
        <a href="?view=history">Your interviews</a>
      </p>
      {error && <p role="alert">{error}</p>}
      {groups === null && !error && <p>Loading problems</p>}
      {groups?.map((group) => (
        <section key={group.role?.id ?? ""} className="role">
          <RoleHeading role={group.role} />
          {group.role && (
            <LevelChoice
              role={group.role}
              chosen={levelOf(group.role)}
              onChoose={(level) => {
                const id = group.role?.id;
                if (id !== undefined) setLevels((now) => ({ ...now, [id]: level }));
              }}
            />
          )}
          <ul className="problems">
            {group.rounds.map(({ name, problem: p }) => (
              <li key={p.id} className="problem">
                {name !== null && <p className="round-name">{name}</p>}
                <h3>{p.title}</h3>
                <p className="problem-meta">
                  {roundTypeOf(p).label}, {p.stages.reduce((sum, s) => sum + s.minutes, 0)} minutes
                </p>
                <button
                  type="button"
                  disabled={starting !== null}
                  onClick={() => void start(p.id, group.role)}
                >
                  {starting === p.id ? "Starting" : "Start"}
                </button>{" "}
                <button
                  type="button"
                  disabled={starting !== null}
                  aria-expanded={notice === p.id}
                  onClick={() => {
                    setNotice(notice === p.id ? null : p.id);
                  }}
                >
                  Spoken interview
                </button>
                {notice === p.id && (
                  <VoiceNotice onBegin={() => void start(p.id, group.role, "voice")} />
                )}
              </li>
            ))}
          </ul>
          {group.role && (
            <AllRounds
              group={group}
              starting={starting}
              onStart={(ids) => void start(ids, group.role)}
            />
          )}
        </section>
      ))}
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
  const minutes = group.rounds.reduce(
    (sum, r) => sum + r.problem.stages.reduce((m, s) => m + s.minutes, 0),
    0,
  );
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
