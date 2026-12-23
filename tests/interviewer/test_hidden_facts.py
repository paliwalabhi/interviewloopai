"""Facts the candidate has to ask for: the interviewer holds them and may say them."""

from pathlib import Path

from interviewloop.content_format import load_pair, load_roles
from interviewloop.content_format.views import candidate_view
from interviewloop.interviewer.leak import LeakGuard
from interviewloop.interviewer.prompt import build_reply_request

PROBLEM = Path(__file__).parents[2] / "content" / "problems" / "shared-case"


def test_the_interviewer_gets_the_facts_and_the_candidate_does_not() -> None:
    problem, _ = load_pair(PROBLEM)
    role = load_roles(PROBLEM.parents[1] / "roles", {problem.id: problem})
    request = build_reply_request(problem, role["ai-engineering"], [], "requirements", 0)
    prompt = request.messages[0].content
    assert problem.facts
    for fact in problem.facts:
        assert fact in prompt
        assert fact not in candidate_view(problem)
    assert "only when the candidate asks" in prompt


def test_saying_a_fact_is_not_a_leak() -> None:
    problem, _ = load_pair(PROBLEM)
    guard = LeakGuard.from_folder(PROBLEM)
    for fact in problem.facts:
        assert guard.findings(fact) == [], fact
