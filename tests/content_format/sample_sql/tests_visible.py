def test_every_member_is_listed():
    assert sorted(row[0] for row in run_sql(query)) == ["ana", "ben", "cy"]


def test_each_row_has_a_name_and_a_count():
    assert all(len(row) == 2 for row in run_sql(query))
