import type { ChatMessage } from "./transcript";

const saidByInterviewer = (m: ChatMessage): boolean =>
  m.role !== "candidate" && m.role !== "notice";

/** What the interviewer last said, which a spoken interview shows with the transcript closed. */
export function latestFromInterviewer(messages: readonly ChatMessage[]): ChatMessage | null {
  return messages.findLast(saidByInterviewer) ?? null;
}

/** The newest notice that nothing from the interviewer has followed. */
export function trailingNotice(messages: readonly ChatMessage[]): string | null {
  const after = messages.slice(messages.findLastIndex(saidByInterviewer) + 1);
  return after.findLast((m) => m.role === "notice")?.text ?? null;
}
