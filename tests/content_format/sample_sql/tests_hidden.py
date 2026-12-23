def test_counts_and_order():
    assert run_sql(query) == [("ana", 3), ("ben", 1), ("cy", 0)]


def test_a_member_with_no_loans_shows_zero():
    assert ("cy", 0) in run_sql(query)
