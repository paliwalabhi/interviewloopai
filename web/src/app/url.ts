// The session id lives in the page address, so a reload or a shared link opens the same interview.

import type { JobLevel } from "../api/schemas";

const PARAM = "session";

export function sessionIdFrom(search: string): string | null {
  const id = new URLSearchParams(search).get(PARAM);
  return id && /^[A-Za-z0-9_-]{1,64}$/.test(id) ? id : null;
}

export function withSessionId(href: string, sessionId: string): string {
  const url = new URL(href);
  url.search = new URLSearchParams({ [PARAM]: sessionId }).toString();
  url.hash = "";
  return url.toString();
}

/** The list of past interviews lives at `?view=history`. */
export function historyFrom(search: string): boolean {
  return new URLSearchParams(search).get("view") === "history";
}

/** The first page's choices so far, in the address, so the browser's Back goes back a step and a
 * link opens the same step. */
export interface Pick {
  role: string | null;
  level: JobLevel | null;
}

const LEVELS: readonly JobLevel[] = ["mid", "senior"];

/** A role id as content files allow it, or `_other`, the choice of problems no role names. */
const ROLE_ID = /^(?:[a-z][a-z0-9_-]{0,63}|_other)$/;

export function pickFrom(search: string): Pick {
  const params = new URLSearchParams(search);
  const role = params.get("role");
  if (role === null || !ROLE_ID.test(role)) return { role: null, level: null };
  const level = LEVELS.find((l) => l === params.get("level")) ?? null;
  return { role, level };
}

export function withPick(href: string, pick: Pick): string {
  const url = new URL(href);
  const params = new URLSearchParams();
  if (pick.role !== null) {
    params.set("role", pick.role);
    if (pick.level !== null) params.set("level", pick.level);
  }
  url.search = params.toString();
  url.hash = "";
  return url.toString();
}
