// When the board saves the drawing: once it has stopped changing for 3 seconds, and at once
// before the interview ends. A drawing that did not change is never sent twice.

import { MAX_SCENE_BYTES, type Scene, sceneBytes } from "./scene";

export const PAUSE_MS = 3000;

export interface DiagramSaverOptions {
  save: (scene: Scene) => Promise<unknown>;
  /** Called instead of sending when the scene is over the server's limit. */
  onTooLarge: (bytes: number) => void;
  /** Called when a save fails. The next change or flush tries again. */
  onError?: (err: unknown) => void;
  /** How long a save took, from building the scene to the server's answer. */
  onSaved?: (ms: number) => void;
  pauseMs?: number;
}

interface Pending {
  key: string;
  build: () => Scene;
}

export class DiagramSaver {
  private readonly options: DiagramSaverOptions;
  private timer: ReturnType<typeof setTimeout> | null = null;
  private pending: Pending | null = null;
  private savedKey: string | null = null;
  private inFlight: Promise<void> | null = null;
  private stopped = false;

  constructor(options: DiagramSaverOptions) {
    this.options = options;
  }

  /** The key of the drawing the board opened with, which is already saved. */
  start(key: string): void {
    this.savedKey = key;
  }

  /** The drawing changed. `build` makes the scene, and runs only when it is saved. */
  change(key: string, build: () => Scene): void {
    if (this.stopped) return;
    // Excalidraw reports selections, scrolls and cursor moves as changes. They leave the key as
    // it is, so they neither start a wait nor push back one that is running.
    const waiting = this.timer !== null || this.inFlight !== null;
    if (key === (waiting ? this.pending?.key : this.savedKey)) return;
    this.pending = { key, build };
    this.clear();
    this.timer = setTimeout(() => {
      this.timer = null;
      void this.saveNow();
    }, this.options.pauseMs ?? PAUSE_MS);
  }

  /** Saves the drawing now if it changed. */
  async flush(): Promise<void> {
    this.clear();
    await this.saveNow();
  }

  stop(): void {
    this.stopped = true;
    this.clear();
  }

  private clear(): void {
    if (this.timer !== null) clearTimeout(this.timer);
    this.timer = null;
  }

  private async saveNow(): Promise<void> {
    if (this.inFlight) await this.inFlight;
    const pending = this.pending;
    if (pending === null || pending.key === this.savedKey) return;
    const started = performance.now();
    const scene = pending.build();
    const bytes = sceneBytes(scene);
    if (bytes > MAX_SCENE_BYTES) {
      this.options.onTooLarge(bytes);
      return;
    }
    const run = this.options.save(scene).then(
      () => {
        this.savedKey = pending.key;
        this.options.onSaved?.(performance.now() - started);
      },
      (err: unknown) => {
        this.options.onError?.(err);
      },
    );
    this.inFlight = run;
    try {
      await run;
    } finally {
      this.inFlight = null;
    }
  }
}
