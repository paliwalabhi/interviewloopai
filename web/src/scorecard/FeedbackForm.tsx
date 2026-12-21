import { type SubmitEvent, useState } from "react";

/** How useful the interview was, from 1 to 5, and words. Stored, never scored. */
export function FeedbackForm({
  onSend,
}: {
  onSend: (rating: number, text: string) => Promise<void>;
}) {
  const [rating, setRating] = useState<number | null>(null);
  const [text, setText] = useState("");
  const [state, setState] = useState<"open" | "sending" | "saved" | "failed">("open");

  const submit = (e: SubmitEvent<HTMLFormElement>): void => {
    e.preventDefault();
    if (rating === null) return;
    setState("sending");
    onSend(rating, text).then(
      () => {
        setState("saved");
      },
      () => {
        setState("failed");
      },
    );
  };

  return (
    <form className="feedback" aria-label="Feedback" onSubmit={submit}>
      <fieldset>
        <legend>How useful was this interview?</legend>
        {[1, 2, 3, 4, 5].map((n) => (
          <label key={n} className="feedback-rating">
            <input
              type="radio"
              name="rating"
              value={n}
              checked={rating === n}
              disabled={state === "saved"}
              onChange={() => {
                setRating(n);
              }}
            />
            {n}
          </label>
        ))}
      </fieldset>
      <label htmlFor="feedback-text">What would make it more useful?</label>
      <textarea
        id="feedback-text"
        value={text}
        maxLength={5000}
        disabled={state === "saved"}
        onChange={(e) => {
          setText(e.target.value);
        }}
      />
      <button type="submit" disabled={rating === null || state === "sending" || state === "saved"}>
        Send feedback
      </button>
      {state === "saved" && <p role="status">Thanks, saved.</p>}
      {state === "failed" && <p role="alert">The feedback was not saved. Try again.</p>}
    </form>
  );
}
