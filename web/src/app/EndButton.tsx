import { useState } from "react";

/** Ends the interview, after asking once, because it cannot be taken back. */
export function EndButton({ busy, onEnd }: { busy: boolean; onEnd: () => void }) {
  const [asking, setAsking] = useState(false);
  // After "Keep going", the keyboard goes back to the button that asked.
  const [declined, setDeclined] = useState(false);
  if (busy) {
    return (
      <button type="button" disabled>
        Saving your work
      </button>
    );
  }
  if (!asking) {
    return (
      <button
        type="button"
        className="primary"
        autoFocus={declined}
        onClick={() => {
          setAsking(true);
        }}
      >
        End the interview
      </button>
    );
  }
  return (
    <div
      className="end-ask"
      role="group"
      aria-label="End the interview?"
      onKeyDown={(e) => {
        if (e.key !== "Escape") return;
        setAsking(false);
        setDeclined(true);
      }}
    >
      <span>You can&apos;t go back.</span>
      <button
        type="button"
        autoFocus
        onClick={() => {
          setAsking(false);
          setDeclined(true);
        }}
      >
        Keep going
      </button>
      <button
        type="button"
        className="primary"
        onClick={() => {
          setAsking(false);
          onEnd();
        }}
      >
        End now
      </button>
    </div>
  );
}
