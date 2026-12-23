// The code editor for a coding interview. It saves snapshots to the log and reports pastes by
// length. Monaco loads only when this component mounts.

import { type RefObject, useEffect, useRef, useState } from "react";

import { ApiError, type ApiClient } from "../api/client";
import { useDarkScheme } from "../app/theme";
import { pastedLength, pasteSignal } from "./integrity";
import { MAX_CODE_CHARS, SnapshotScheduler } from "./snapshots";

export interface CodeEditorProps {
  client: ApiClient;
  sessionId: string;
  /** The code to open with and the seq of its snapshot, if it came from the log. */
  initial: { code: string; seq: number | null };
  readOnly: boolean;
  /** Filled with the scheduler, so the page can save before a test run or the end. */
  snapshots: RefObject<SnapshotScheduler | null>;
  /** The language the candidate writes, for highlighting and for each saved snapshot. */
  language: "python" | "sql";
}

function describe(err: unknown): string {
  return err instanceof ApiError ? err.message : "Something went wrong.";
}

export function CodeEditor({
  client,
  sessionId,
  initial,
  readOnly,
  snapshots,
  language,
}: CodeEditorProps) {
  const host = useRef<HTMLDivElement>(null);
  const [status, setStatus] = useState<"loading" | "ready" | "failed">("loading");
  const [problem, setProblem] = useState<string | null>(null);
  const readOnlyRef = useRef(readOnly);
  readOnlyRef.current = readOnly;
  const editorRef = useRef<{ updateOptions: (o: { readOnly: boolean }) => void } | null>(null);

  const dark = useDarkScheme();
  const theme = dark ? "vs-dark" : "vs";
  const themeRef = useRef(theme);
  themeRef.current = theme;
  const setThemeRef = useRef<((name: string) => void) | null>(null);
  useEffect(() => {
    setThemeRef.current?.(theme);
  }, [theme]);

  // The editor is made once per session; `initial` is read only on the first mount.
  const initialRef = useRef(initial);

  useEffect(() => {
    const run = { cancelled: false };
    const disposers: (() => void)[] = [];
    const scheduler = new SnapshotScheduler({
      save: async (code) => (await client.sendCode(sessionId, code, language)).seq,
      onTooLong: (chars) => {
        setProblem(
          `Your code has ${chars.toLocaleString()} characters, over the ${MAX_CODE_CHARS.toLocaleString()} that can be saved. Shorten it to keep saving.`,
        );
      },
      onError: (err) => {
        setProblem(`Your latest code isn't saved yet: ${describe(err)}`);
      },
    });
    scheduler.start(initialRef.current.code, initialRef.current.seq);
    snapshots.current = scheduler;

    void import("./monaco").then(
      ({ monaco }) => {
        if (run.cancelled || !host.current) return;
        const editor = monaco.editor.create(host.current, {
          value: initialRef.current.code,
          language,
          theme: themeRef.current,
          automaticLayout: true,
          minimap: { enabled: false },
          fontSize: 14,
          tabSize: 4,
          insertSpaces: true,
          scrollBeyondLastLine: false,
          readOnly: readOnlyRef.current,
          ariaLabel: "Code editor",
        });
        // Save code with \n line ends whatever the browser's platform, so snapshots compare
        // and run the same everywhere. Monaco may pick \r\n by default.
        editor.getModel()?.setEOL(monaco.editor.EndOfLineSequence.LF);
        editorRef.current = editor;
        setThemeRef.current = (name) => {
          monaco.editor.setTheme(name);
        };
        const change = editor.onDidChangeModelContent(() => {
          setProblem(null);
          scheduler.change(editor.getValue());
        });
        // Read the pasted text's length before Monaco handles the event. Monaco's own paste
        // event does not always carry the clipboard, and its inserted range can differ.
        let clipboardText: string | undefined;
        const capture = (e: ClipboardEvent): void => {
          clipboardText = e.clipboardData?.getData("text/plain");
        };
        const root = host.current;
        root.addEventListener("paste", capture, true);
        const paste = editor.onDidPaste((e) => {
          const chars = pastedLength(
            clipboardText ?? e.clipboardEvent?.clipboardData?.getData("text/plain"),
            editor.getModel()?.getValueLengthInRange(e.range),
          );
          clipboardText = undefined;
          if (chars > 0) {
            client.sendIntegrity(sessionId, pasteSignal(chars)).catch((err: unknown) => {
              setProblem(`A paste wasn't recorded: ${describe(err)}`);
            });
          }
        });
        disposers.push(
          () => {
            change.dispose();
          },
          () => {
            paste.dispose();
          },
          () => {
            root.removeEventListener("paste", capture, true);
          },
          () => {
            editor.dispose();
          },
        );
        setStatus("ready");
      },
      () => {
        if (!run.cancelled) setStatus("failed");
      },
    );

    return () => {
      run.cancelled = true;
      void scheduler.flush();
      scheduler.stop();
      if (snapshots.current === scheduler) snapshots.current = null;
      editorRef.current = null;
      setThemeRef.current = null;
      for (const dispose of disposers.reverse()) dispose();
    };
    // A session's language never changes, so the editor is still made once.
  }, [client, sessionId, snapshots, language]);

  useEffect(() => {
    editorRef.current?.updateOptions({ readOnly });
    if (readOnly) snapshots.current?.stop();
  }, [readOnly, snapshots]);

  return (
    <section className="editor" aria-label="Code">
      {status === "loading" && <p className="editor-note">Loading the editor</p>}
      {status === "failed" && (
        <p className="editor-note" role="alert">
          The editor could not load. Reload the page to try again.
        </p>
      )}
      <div className="editor-host" ref={host} data-testid="code-editor" />
      {problem && (
        <p className="editor-note editor-problem" role="status">
          {problem}
        </p>
      )}
    </section>
  );
}
