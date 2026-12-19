import { formatClock, type TimerView } from "./clock";

export function Timer({ view, ended }: { view: TimerView; ended: boolean }) {
  if (ended) {
    return (
      <div className="timer" role="timer">
        The interview is over.
      </div>
    );
  }
  const { stageLeftMs, totalLeftMs } = view;
  const over = stageLeftMs !== null && stageLeftMs < 0;
  return (
    <div className={over ? "timer timer-over" : "timer"} role="timer" aria-live="off">
      {stageLeftMs !== null && (
        <span data-testid="stage-time">
          {over
            ? `Over by ${formatClock(stageLeftMs)}`
            : `${formatClock(stageLeftMs)} left in this stage`}
        </span>
      )}
      {totalLeftMs !== null && (
        <span className="timer-total" data-testid="total-time">
          {formatClock(Math.max(0, totalLeftMs))} left in the interview
        </span>
      )}
    </div>
  );
}
