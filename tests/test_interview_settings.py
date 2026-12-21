import pytest
from pydantic import ValidationError

from interviewloop.settings import InterviewSettings

NAMES = [
    "INTERVIEWLOOP_DEADLINE_MODE",
    "INTERVIEWLOOP_GRACE_SECONDS",
    "INTERVIEWLOOP_REPLY_MODE",
    "INTERVIEWLOOP_STUCK_MINUTES_CODING",
    "INTERVIEWLOOP_STUCK_MINUTES_DESIGN",
    "INTERVIEWLOOP_HINT_OFFER_MINUTES_CODING",
    "INTERVIEWLOOP_HINT_OFFER_MINUTES_DESIGN",
]


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in NAMES:
        monkeypatch.delenv(name, raising=False)


def settings() -> InterviewSettings:
    return InterviewSettings(_env_file=None)


def test_defaults_match_the_documented_ones() -> None:
    s = settings()
    assert s.reply_mode == "checked"
    assert not {"deadline_mode", "grace_seconds"} & set(type(s).model_fields)
    for kind in ("coding", "design"):
        timing = s.hint_timing(kind)
        assert (timing.stuck_after_ms, timing.offer_after_ms) == (180_000, 360_000)


def test_each_interview_type_has_its_own_hint_times(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INTERVIEWLOOP_STUCK_MINUTES_CODING", "2")
    monkeypatch.setenv("INTERVIEWLOOP_HINT_OFFER_MINUTES_DESIGN", "10")
    s = settings()
    assert s.hint_timing("coding").stuck_after_ms == 120_000
    assert s.hint_timing("coding").offer_after_ms == 360_000
    assert s.hint_timing("design").offer_after_ms == 600_000


def test_an_offer_time_of_zero_turns_the_offer_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INTERVIEWLOOP_HINT_OFFER_MINUTES_CODING", "0")
    assert settings().hint_timing("coding").offer_after_ms == 0


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("INTERVIEWLOOP_DEADLINE_MODE", "whenever"),
        ("INTERVIEWLOOP_REPLY_MODE", "fast"),
        ("INTERVIEWLOOP_GRACE_SECONDS", "-1"),
        ("INTERVIEWLOOP_STUCK_MINUTES_CODING", "0"),
        ("INTERVIEWLOOP_HINT_OFFER_MINUTES_DESIGN", "-5"),
    ],
)
def test_a_bad_value_fails_at_startup(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    monkeypatch.setenv(name, value)
    with pytest.raises(ValidationError):
        settings()


def test_every_new_variable_is_in_the_example_file() -> None:
    from pathlib import Path

    example = (Path(__file__).parents[1] / ".env.example").read_text()
    for name in NAMES:
        assert f"{name}=" in example
