// Paste and focus loss, sent as integrity signals. They are recorded and shown, never scored,
// and a paste sends only its length.

export type IntegritySignal =
  { signal: "paste"; chars: number } | { signal: "focus_loss"; duration_ms: number };

/**
 * The length of a paste: the clipboard text's length when the browser gives it, else the length
 * of the range the editor inserted. Only the length leaves the browser.
 */
export function pastedLength(
  clipboardText: string | undefined,
  insertedLength: number | undefined,
): number {
  if (clipboardText !== undefined && clipboardText !== "") return clipboardText.length;
  return insertedLength ?? 0;
}

export function pasteSignal(chars: number): IntegritySignal {
  return { signal: "paste", chars };
}

/** A paste into the chat box, sent by its length like a paste into the editor. Empty sends none. */
export function chatPasteSignal(clipboardText: string | undefined): IntegritySignal | null {
  if (clipboardText === undefined || clipboardText === "") return null;
  return pasteSignal(clipboardText.length);
}

/** Turns blur, hidden-tab and return events into one `focus_loss` for each time away. */
export class FocusTracker {
  private readonly now: () => number;
  private readonly send: (signal: IntegritySignal) => void;
  private awaySince: number | null = null;

  constructor(now: () => number, send: (signal: IntegritySignal) => void) {
    this.now = now;
    this.send = send;
  }

  away(): void {
    this.awaySince ??= this.now();
  }

  back(): void {
    if (this.awaySince === null) return;
    const duration = Math.max(0, Math.round(this.now() - this.awaySince));
    this.awaySince = null;
    this.send({ signal: "focus_loss", duration_ms: duration });
  }
}

/** Listens to the page and reports each time it loses focus. Returns a function that stops it. */
export function watchFocus(send: (signal: IntegritySignal) => void): () => void {
  const tracker = new FocusTracker(() => performance.now(), send);
  const onVisibility = (): void => {
    if (document.visibilityState === "hidden") tracker.away();
    else if (document.hasFocus()) tracker.back();
  };
  const onBlur = (): void => {
    tracker.away();
  };
  const onFocus = (): void => {
    tracker.back();
  };
  window.addEventListener("blur", onBlur);
  window.addEventListener("focus", onFocus);
  document.addEventListener("visibilitychange", onVisibility);
  return () => {
    window.removeEventListener("blur", onBlur);
    window.removeEventListener("focus", onFocus);
    document.removeEventListener("visibilitychange", onVisibility);
  };
}
