// The session id lives in the page address, so a reload or a shared link opens the same interview.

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
