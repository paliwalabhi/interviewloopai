// When the editor saves a code snapshot: after the candidate pauses for 2 seconds with code that
// changed, and at once before a test run. Unchanged code is never sent twice.

/** The server refuses code over this many characters (docs/api.md, `CodeIn`). */
export const MAX_CODE_CHARS = 100_000;

export const PAUSE_MS = 2000;

export interface SnapshotOptions {
  /** Sends the code and resolves with the snapshot event's seq. */
  save: (code: string) => Promise<number>;
  /** Called instead of sending when the code is over the limit. */
  onTooLong: (chars: number) => void;
  /** Called when a save fails. The next change or flush tries again. */
  onError?: (err: unknown) => void;
  pauseMs?: number;
}

export class SnapshotScheduler {
  private readonly options: SnapshotOptions;
  private timer: ReturnType<typeof setTimeout> | null = null;
  private current: string | null = null;
  private saved: { code: string; seq: number | null } | null = null;
  private inFlight: Promise<number | null> | null = null;
  private stopped = false;

  constructor(options: SnapshotOptions) {
    this.options = options;
  }

  /** The code the editor opened with: the starter code, or the last snapshot and its seq. */
  start(code: string, seq: number | null = null): void {
    this.current = code;
    this.saved = { code, seq };
  }

  change(code: string): void {
    if (this.stopped) return;
    this.current = code;
    this.clear();
    this.timer = setTimeout(() => {
      this.timer = null;
      void this.saveNow();
    }, this.options.pauseMs ?? PAUSE_MS);
  }

  /**
   * Saves the code now if it changed. Resolves with the seq of the snapshot that holds it, or
   * null when there is none. With `force`, unchanged starter code is saved too, because a test
   * run must name a snapshot.
   */
  async flush(options: { force?: boolean } = {}): Promise<number | null> {
    this.clear();
    return this.saveNow(options.force ?? false);
  }

  /** The code a test run should use and the seq of its snapshot, saving it first if needed. */
  async snapshotForRun(): Promise<{ code: string; seq: number } | null> {
    const code = this.current;
    if (code === null) return null;
    const seq = await this.flush({ force: true });
    return seq === null ? null : { code: this.saved?.code ?? code, seq };
  }

  stop(): void {
    this.stopped = true;
    this.clear();
  }

  private clear(): void {
    if (this.timer !== null) clearTimeout(this.timer);
    this.timer = null;
  }

  private async saveNow(force = false): Promise<number | null> {
    if (this.inFlight) await this.inFlight;
    const code = this.current;
    if (code === null) return null;
    if (this.saved?.code === code && (this.saved.seq !== null || !force)) return this.saved.seq;
    if (code.length > MAX_CODE_CHARS) {
      this.options.onTooLong(code.length);
      return null;
    }
    const run = this.options.save(code).then(
      (seq) => {
        this.saved = { code, seq };
        return seq;
      },
      (err: unknown) => {
        this.options.onError?.(err);
        return null;
      },
    );
    this.inFlight = run;
    try {
      return await run;
    } finally {
      this.inFlight = null;
    }
  }
}
