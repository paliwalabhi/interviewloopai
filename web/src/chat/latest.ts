import type { ChatMessage } from "./transcript";

/**
 * The newest line that is not the candidate's: what the interviewer last said, or a notice. A
 * spoken interview shows it while the transcript is closed.
 */
export function latestFromInterviewer(messages: readonly ChatMessage[]): ChatMessage | null {
  return messages.findLast((m) => m.role !== "candidate") ?? null;
}
