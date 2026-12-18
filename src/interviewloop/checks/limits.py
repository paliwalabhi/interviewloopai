"""Request limits per model, from ``check_limits.toml``."""

import tomllib
from pathlib import Path

from pydantic import BaseModel, ConfigDict


class Limit(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    requests_per_minute: int
    requests_per_day: int

    @property
    def pace_seconds(self) -> float:
        return 60.0 / self.requests_per_minute


def load_limits(path: Path) -> dict[str, Limit]:
    if not path.exists():
        return {}
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    return {spec: Limit.model_validate(row) for spec, row in raw.get("models", {}).items()}
