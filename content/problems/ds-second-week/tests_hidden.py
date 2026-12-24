def _weeks():
    return {
        str(week): (int(signed_up), int(came_back), round(float(rate), 2))
        for week, signed_up, came_back, rate in run_sql(query)
    }


def _april_week(setup):
    """Add the users and lessons in setup to the tables, run the query, and return the row for
    the week of Monday 6 April, which has no other signups, or None if there is no such row."""
    for week, signed_up, came_back, rate in run_sql(setup + "\n" + query):
        if str(week) == "2026-04-06":
            return (int(signed_up), int(came_back), round(float(rate), 2))
    return None


def test_one_row_per_signup_week_oldest_first():
    assert [str(row[0]) for row in run_sql(query)] == ["2026-03-02", "2026-03-09", "2026-03-16"]


def test_the_whole_result():
    assert _weeks() == {
        "2026-03-02": (6, 3, 0.5),
        "2026-03-09": (3, 2, 0.67),
        "2026-03-16": (2, 0, 0.0),
    }


def test_a_sunday_signup_belongs_to_the_week_that_began_on_monday():
    setup = """
        insert into users values (100, date '2026-04-12', 'IN');
        insert into lessons values (100, date '2026-04-13');
    """
    assert _april_week(setup) == (1, 0, 0.0)


def test_a_user_with_no_lessons_counts_as_signed_up():
    setup = "insert into users values (100, date '2026-04-07', 'IN');"
    assert _april_week(setup) == (1, 0, 0.0)


def test_day_7_and_day_13_are_the_second_week():
    setup = """
        insert into users values (100, date '2026-04-06', 'IN'), (101, date '2026-04-06', 'BR');
        insert into lessons values (100, date '2026-04-13'), (101, date '2026-04-19');
    """
    assert _april_week(setup) == (2, 2, 1.0)


def test_day_5_is_not_the_second_week():
    # Signed up on a Thursday and came back the next Tuesday: the next calendar week, but day 5.
    setup = """
        insert into users values (100, date '2026-04-09', 'DE');
        insert into lessons values (100, date '2026-04-14');
    """
    assert _april_week(setup) == (1, 0, 0.0)


def test_day_14_is_not_the_second_week():
    setup = """
        insert into users values (100, date '2026-04-06', 'IN');
        insert into lessons values (100, date '2026-04-20');
    """
    assert _april_week(setup) == (1, 0, 0.0)


def test_a_user_with_several_second_week_lessons_counts_once():
    setup = """
        insert into users values (100, date '2026-04-06', 'BR');
        insert into lessons values (100, date '2026-04-14'), (100, date '2026-04-16');
    """
    assert _april_week(setup) == (1, 1, 1.0)


def test_lessons_from_unknown_users_are_ignored():
    setup = """
        insert into users values (100, date '2026-04-06', 'IN');
        insert into lessons values (100, date '2026-04-07'), (200, date '2026-04-14');
    """
    assert _april_week(setup) == (1, 0, 0.0)


def test_a_week_with_no_returns_shows_zero():
    assert _weeks().get("2026-03-16", (None, None, None))[1:] == (0, 0.0)


def test_return_rate_is_a_fraction_rounded_to_two_places():
    setup = """
        insert into users values
            (100, date '2026-04-06', 'IN'), (101, date '2026-04-07', 'BR'),
            (102, date '2026-04-08', 'DE');
        insert into lessons values
            (100, date '2026-04-14'), (101, date '2026-04-15'), (102, date '2026-04-09');
    """
    assert _april_week(setup) == (3, 2, 0.67)
