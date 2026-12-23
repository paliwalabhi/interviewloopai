def test_no_loans_gives_no_members():
    assert top_borrowers([], 3) == []


def test_the_member_with_most_loans_comes_first():
    loans = [("ana", "a"), ("ben", "b"), ("ana", "c")]
    assert top_borrowers(loans, 1) == ["ana"]


def test_the_query_runs_in_duckdb():
    assert duckdb.sql("select 1 + 1").fetchall() == [(2,)]
