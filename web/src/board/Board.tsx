// The drawing board for a design interview. It saves the scene to the log once the drawing stops
// changing for 3 seconds, and the page saves it before the interview ends.

import { lazy, type RefObject, Suspense, useEffect, useRef, useState } from "react";

import { ApiError, type ApiClient } from "../api/client";
import { DiagramSaver } from "./saver";
import { MAX_SCENE_BYTES, type Scene, sceneKey, toScene, type ElementLike } from "./scene";

const ExcalidrawBoard = lazy(() => import("./ExcalidrawBoard"));

export interface BoardProps {
  client: ApiClient;
  sessionId: string;
  /** The last saved scene, read once when the board opens. */
  initialScene: Scene | null;
  readOnly: boolean;
  /** Filled with the saver, so the page can save before the end. */
  saver: RefObject<DiagramSaver | null>;
}

function describe(err: unknown): string {
  return err instanceof ApiError ? err.message : "Something went wrong.";
}

function savedElements(scene: Scene | null): readonly ElementLike[] {
  const elements = scene?.elements;
  return Array.isArray(elements) ? (elements as ElementLike[]) : [];
}

export function Board({ client, sessionId, initialScene, readOnly, saver }: BoardProps) {
  const [problem, setProblem] = useState<string | null>(null);
  const [lastSaveMs, setLastSaveMs] = useState<number | null>(null);
  const initial = useRef(initialScene);
  const own = useRef<DiagramSaver | null>(null);

  useEffect(() => {
    const s = new DiagramSaver({
      save: (scene) => client.sendDiagram(sessionId, scene),
      onTooLarge: (bytes) => {
        setProblem(
          `Your drawing is ${(bytes / 1_000_000).toFixed(1)} MB, over the ${String(MAX_SCENE_BYTES / 1_000_000)} MB that can be saved. Remove some of it to keep saving.`,
        );
      },
      onError: (err) => {
        setProblem(`Your latest drawing isn't saved yet: ${describe(err)}`);
      },
      onSaved: (ms) => {
        setProblem(null);
        setLastSaveMs(Math.round(ms));
      },
    });
    s.start(sceneKey(savedElements(initial.current)));
    own.current = s;
    saver.current = s;
    return () => {
      s.stop();
      if (saver.current === s) saver.current = null;
    };
  }, [client, sessionId, saver]);

  useEffect(() => {
    if (readOnly) own.current?.stop();
  }, [readOnly]);

  return (
    <div className="board-pane">
      <div
        className="board-host"
        data-testid="board"
        data-last-save-ms={lastSaveMs ?? undefined}
        aria-label="Drawing board"
      >
        <Suspense fallback={<p className="board-loading">Loading the board</p>}>
          <ExcalidrawBoard
            initialScene={initial.current}
            readOnly={readOnly}
            onChange={(elements, background) => {
              own.current?.change(sceneKey(elements), () => toScene(elements, background));
            }}
          />
        </Suspense>
      </div>
      {problem && (
        <p className="board-problem" role="status">
          {problem}
        </p>
      )}
    </div>
  );
}
