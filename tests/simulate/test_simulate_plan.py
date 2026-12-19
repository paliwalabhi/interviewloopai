from simulate_fakes import all_scripts

from interviewloop.simulate.runner import make_plan


def test_twenty_runs_are_ten_for_each_problem_and_cover_every_mode_pair() -> None:
    plans = make_plan(all_scripts(), 20)
    assert [p.index for p in plans] == list(range(1, 21))
    for problem_id in ("token-budget", "shared-case"):
        mine = [p for p in plans if p.script.problem_id == problem_id]
        assert len(mine) == 10
        assert {(p.reply_mode, p.deadline_mode) for p in mine} >= {
            (r, d) for r in ("checked", "streamed") for d in ("auto", "grace", "warn")
        }
    assert {p.script.kind for p in plans} == {s.kind for s in all_scripts()}


def test_the_same_input_gives_the_same_plan() -> None:
    assert make_plan(all_scripts(), 20) == make_plan(all_scripts(), 20)
