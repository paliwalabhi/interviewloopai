import { formatClock, type TimerView } from "./clock";

export function Timer({ view, ended }: { view: TimerView; ended: boolean }) {
  return (
    <>
      <div className={view.ending ? "timer timer-ending" : "timer"} role="timer" aria-live="off">
        {ended
          ? "The interview is over."
          : view.leftMs !== null && (
              <span data-testid="total-time">{formatClock(view.leftMs)} left</span>
            )}
      </div>
      {/* Always on the page, so a screen reader reads the text once, when it arrives. */}
      <p role="status" className={view.ending ? "ending-banner" : "visually-hidden"}>
        {view.ending ? "The interview ends in 5 minutes or less." : ""}
      </p>
    </>
  );
}
