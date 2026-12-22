import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "scripts" / "ci-seen.sh"


def decide(hit: str, python: str, web: str, any_: str) -> dict[str, str]:
    done = subprocess.run(  # noqa: S603
        ["bash", str(SCRIPT), hit, python, web, any_],  # noqa: S607
        capture_output=True,
        text=True,
        check=True,
    )
    return dict(line.split("=") for line in done.stdout.split())


def test_a_tree_that_already_passed_runs_no_job() -> None:
    assert decide("true", "true", "true", "true") == {
        "python": "false",
        "web": "false",
        "any": "false",
        "cached": "true",
    }


@pytest.mark.parametrize("hit", ["false", ""])
def test_a_tree_not_seen_runs_what_the_changes_need(hit: str) -> None:
    assert decide(hit, "true", "false", "true") == {
        "python": "true",
        "web": "false",
        "any": "true",
        "cached": "false",
    }
