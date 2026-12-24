// Monaco, loaded only when a coding interview opens the editor, so it stays out of the first
// page load. Only the core editor and the highlighting for Python and SQL are bundled.
import * as monaco from "monaco-editor/editor/editor.api";
import "monaco-editor/languages/definitions/python/register";
import "monaco-editor/languages/definitions/sql/register";
import EditorWorker from "monaco-editor/editor/editor.worker?worker";

globalThis.MonacoEnvironment = {
  getWorker: () => new EditorWorker(),
};

export { monaco };
