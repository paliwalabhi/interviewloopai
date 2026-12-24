"""One thing wrong with a piece of content, whoever found it."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

Severity = Literal["error", "warning"]


class Finding(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    rule: str
    file: str
    # The signal, hint or field at fault, as named in ``file``.
    target: str
    message: str
    severity: Severity
