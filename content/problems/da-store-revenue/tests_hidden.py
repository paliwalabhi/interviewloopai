def _norm(row):
    store, month, net, change = row
    return (
        store,
        str(month),
        round(float(net), 2),
        None if change is None else round(float(change), 2),
    )


def _rows(sql):
    return [_norm(row) for row in run_sql(sql)]


def _zeta(setup):
    """Add the orders and refunds in setup to the tables, run the query, and return the rows of
    the store 'zeta', which has no other orders, as (month, net_revenue, change)."""
    return [row[1:] for row in _rows(setup + "\n" + query) if row[0] == "zeta"]


def test_one_row_per_store_and_month_in_order():
    assert [row[:2] for row in _rows(query)] == [
        ("north", "2026-01-01"),
        ("north", "2026-02-01"),
        ("north", "2026-03-01"),
        ("south", "2026-01-01"),
        ("south", "2026-03-01"),
        ("south", "2026-04-01"),
    ]


def test_the_whole_result():
    assert _rows(query) == [
        ("north", "2026-01-01", 80.0, None),
        ("north", "2026-02-01", 50.0, -30.0),
        ("north", "2026-03-01", 95.0, 45.0),
        ("south", "2026-01-01", 80.0, None),
        ("south", "2026-03-01", 0.0, None),
        ("south", "2026-04-01", 25.0, 25.0),
    ]


def test_refunds_are_taken_off():
    setup = """
        insert into orders values (100, 'zeta', date '2026-06-10', 100.00);
        insert into refunds values (100, date '2026-06-12', 30.00);
    """
    assert _zeta(setup) == [("2026-06-01", 70.0, None)]


def test_a_refund_counts_in_the_month_of_its_order():
    setup = """
        insert into orders values (100, 'zeta', date '2026-06-30', 50.00);
        insert into refunds values (100, date '2026-07-02', 20.00);
    """
    assert _zeta(setup) == [("2026-06-01", 30.0, None)]


def test_two_refunds_of_one_order_are_both_taken_off_and_the_order_counts_once():
    setup = """
        insert into orders values (100, 'zeta', date '2026-06-10', 100.00);
        insert into refunds values (100, date '2026-06-11', 10.00), (100, date '2026-06-20', 15.00);
    """
    assert _zeta(setup) == [("2026-06-01", 75.0, None)]


def test_an_order_with_no_refund_counts_in_full():
    setup = """
        insert into orders values
            (100, 'zeta', date '2026-06-10', 40.00), (101, 'zeta', date '2026-06-11', 60.00);
        insert into refunds values (101, date '2026-06-12', 60.00);
    """
    assert _zeta(setup) == [("2026-06-01", 40.0, None)]


def test_change_is_this_month_minus_the_month_before():
    setup = """
        insert into orders values
            (100, 'zeta', date '2026-06-10', 50.00), (101, 'zeta', date '2026-07-10', 80.00);
    """
    assert _zeta(setup) == [("2026-06-01", 50.0, None), ("2026-07-01", 80.0, 30.0)]


def test_a_month_after_a_month_with_no_orders_has_no_change():
    setup = """
        insert into orders values
            (100, 'zeta', date '2026-06-10', 50.00), (101, 'zeta', date '2026-08-10', 80.00);
    """
    assert _zeta(setup) == [("2026-06-01", 50.0, None), ("2026-08-01", 80.0, None)]


def test_a_fully_refunded_month_shows_zero():
    setup = """
        insert into orders values (100, 'zeta', date '2026-06-10', 40.00);
        insert into refunds values (100, date '2026-06-11', 40.00);
    """
    assert _zeta(setup) == [("2026-06-01", 0.0, None)]
