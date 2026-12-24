def _rows():
    return [tuple(row) for row in run_sql(query)]


def test_each_row_has_four_columns():
    assert _rows() and all(len(row) == 4 for row in _rows())


def test_one_row_per_store_and_month_in_order():
    assert [(row[0], str(row[1])) for row in _rows()] == [
        ("north", "2026-01-01"),
        ("north", "2026-02-01"),
        ("north", "2026-03-01"),
        ("south", "2026-01-01"),
        ("south", "2026-03-01"),
        ("south", "2026-04-01"),
    ]


def test_a_first_month_has_no_change():
    assert all(row[3] is None for row in _rows() if str(row[1]) == "2026-01-01")
