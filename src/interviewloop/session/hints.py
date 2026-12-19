"""When the interviewer may offer a hint. Both times are settings for each interview type."""

from dataclasses import dataclass


@dataclass(frozen=True)
class HintTiming:
    stuck_after_ms: int  # when the model is asked whether to offer a hint
    offer_after_ms: int  # when code offers one itself; 0 turns the offer off
