import type { StageView } from "./clock";

const label: Record<StageView["status"], string> = {
  done: "done",
  current: "now",
  upcoming: "to come",
  not_reached: "not reached",
};

export function StageBar({ stages }: { stages: readonly StageView[] }) {
  return (
    <nav aria-label="Interview stages">
      <ol className="stage-bar">
        {stages.map((s) => (
          <li
            key={s.id}
            className={`stage stage-${s.status}`}
            aria-current={s.status === "current" ? "step" : undefined}
          >
            <span className="stage-name">{s.name}</span>
            <span className="stage-meta">
              {s.minutes} min, {label[s.status]}
            </span>
          </li>
        ))}
      </ol>
    </nav>
  );
}
