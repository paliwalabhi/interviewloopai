def _rows():
    return [tuple(row) for row in run_sql(query)]


def test_each_row_has_four_columns():
    assert _rows() and all(len(row) == 4 for row in _rows())


def test_one_row_per_signup_week_oldest_first():
    assert [str(row[0]) for row in _rows()] == ["2026-03-02", "2026-03-09", "2026-03-16"]


def test_every_user_is_counted_in_a_week():
    assert sum(int(row[1]) for row in _rows()) == 11
