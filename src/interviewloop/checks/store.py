"""What one run saves, so it can stop and resume, and how many calls a day has used."""

import json
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path

from pydantic import TypeAdapter

from interviewloop.checks.types import MixedRunError, Versions, check_versions
from interviewloop.evaluator.evaluate import Evaluation

_EVALUATION = TypeAdapter(Evaluation)


class RunStore:
    """``units.jsonl`` holds one line per finished unit: its key, versions and evaluation.

    ``versions`` has what this run would produce each unit with, by key. A saved unit it does not
    name belongs to other sessions, and no check of this run reads it."""

    def __init__(self, folder: Path, versions: Mapping[str, Versions]) -> None:
        self.folder = folder
        self.versions = versions
        self.path = folder / "units.jsonl"

    def load(self) -> dict[str, Evaluation]:
        """The finished units. Raises ``MixedRunError`` if one came from other versions, or
        none is from the sessions of this run."""
        done: dict[str, Evaluation] = {}
        if self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                row = json.loads(line)
                now = self.versions.get(row["key"])
                if now is not None:
                    saved = Versions.model_validate(row["versions"]) if "versions" in row else None
                    check_versions(self.folder.name, row["key"], saved, now)
                done[row["key"]] = _EVALUATION.validate_python(row["evaluation"])
        # The report covers this run's sessions only, so it would drop every saved result.
        if done and not done.keys() & self.versions.keys():
            raise MixedRunError(
                f"run {self.folder.name} cannot be resumed: none of its {len(done)} saved "
                f"results is from the sessions of this run, such as {next(iter(done))}. Its "
                "report would be replaced. Nothing was run. Resume with the --fixtures it "
                "started with, or start a new run with another --run-id."
            )
        return done

    def append(self, key: str, evaluation: Evaluation) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        row = {
            "key": key,
            "versions": self.versions[key].model_dump(),
            "evaluation": json.loads(_EVALUATION.dump_json(evaluation)),
        }
        with self.path.open("a", encoding="utf-8") as out:
            out.write(json.dumps(row) + "\n")


class DayLedger:
    """Calls made today per model, so the daily quota holds across runs."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def _read(self) -> dict[str, dict[str, int]]:
        if not self.path.exists():
            return {}
        data: dict[str, dict[str, int]] = json.loads(self.path.read_text(encoding="utf-8"))
        return data

    @staticmethod
    def _today() -> str:
        return datetime.now(UTC).date().isoformat()

    def used_today(self, spec: str) -> int:
        return self._read().get(self._today(), {}).get(spec, 0)

    def add(self, spec: str, calls: int) -> None:
        data = self._read()
        day = data.setdefault(self._today(), {})
        day[spec] = day.get(spec, 0) + calls
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({self._today(): day}), encoding="utf-8")
