// Excalidraw itself, in its own chunk so it loads only when a design interview opens the board.
// Its fonts come from this site's /excalidraw/ files, copied at build, never from a CDN.

import "@excalidraw/excalidraw/index.css";

import { Excalidraw } from "@excalidraw/excalidraw";

import { useDarkScheme } from "../app/theme";
import type { ElementLike, Scene } from "./scene";

window.EXCALIDRAW_ASSET_PATH = "/excalidraw/";

export interface ExcalidrawBoardProps {
  /** The saved scene to open with, or null for an empty board. */
  initialScene: Scene | null;
  readOnly: boolean;
  onChange: (elements: readonly ElementLike[], viewBackgroundColor: string) => void;
}

function initialData(scene: Scene | null) {
  if (scene === null) return { scrollToContent: true };
  const elements = Array.isArray(scene.elements) ? scene.elements : [];
  return {
    // A saved scene is Excalidraw's own format; Excalidraw checks and repairs it on load.
    elements: elements as never,
    scrollToContent: true,
  };
}

export default function ExcalidrawBoard({
  initialScene,
  readOnly,
  onChange,
}: ExcalidrawBoardProps) {
  const dark = useDarkScheme();
  return (
    <Excalidraw
      theme={dark ? "dark" : "light"}
      initialData={initialData(initialScene)}
      viewModeEnabled={readOnly}
      onChange={(elements, appState) => {
        onChange(elements, appState.viewBackgroundColor);
      }}
      UIOptions={{
        canvasActions: {
          loadScene: false,
          saveToActiveFile: false,
          export: false,
          saveAsImage: false,
        },
      }}
    />
  );
}
