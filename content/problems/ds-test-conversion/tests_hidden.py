def _assignments(rows):
    """A test's assignments: (user_id, variant, assigned_at) rows."""
    return pd.DataFrame(
        {
            "user_id": pd.Series([row[0] for row in rows], dtype="int64"),
            "variant": pd.Series([row[1] for row in rows], dtype="object"),
            "assigned_at": pd.to_datetime(pd.Series([row[2] for row in rows], dtype="object")),
        }
    )


def _orders(rows):
    """A test's orders: (user_id, ordered_at, amount) rows."""
    return pd.DataFrame(
        {
            "user_id": pd.Series([row[0] for row in rows], dtype="int64"),
            "ordered_at": pd.to_datetime(pd.Series([row[1] for row in rows], dtype="object")),
            "amount": pd.Series([row[2] for row in rows], dtype="float64"),
        }
    )


def _counts(result):
    """Each variant's (users, converted) as plain ints."""
    return {
        variant: (int(row["users"]), int(row["converted"])) for variant, row in result.iterrows()
    }


def test_users_and_conversions_are_counted_per_variant():
    assignments = _assignments(
        [
            (1, "control", "2026-05-01 09:00"),
            (2, "control", "2026-05-01 09:30"),
            (3, "treatment", "2026-05-01 10:00"),
            (4, "treatment", "2026-05-01 10:30"),
            (5, "treatment", "2026-05-01 11:00"),
        ]
    )
    orders = _orders(
        [
            (1, "2026-05-02 08:00", 22.0),
            (3, "2026-05-01 12:00", 15.0),
            (5, "2026-05-03 18:00", 40.0),
        ]
    )
    result = conversion_by_variant(assignments, orders)
    assert _counts(result) == {"control": (2, 1), "treatment": (3, 2)}


def test_the_index_is_the_variants_in_order_and_the_columns_are_named():
    assignments = _assignments(
        [(1, "treatment", "2026-05-01 09:00"), (2, "control", "2026-05-01 09:00")]
    )
    result = conversion_by_variant(assignments, _orders([]))
    assert list(result.index) == ["control", "treatment"]
    assert list(result.columns) == ["users", "converted", "rate"]


def test_rate_is_a_fraction():
    assignments = _assignments(
        [
            (1, "control", "2026-05-01 09:00"),
            (2, "control", "2026-05-01 09:00"),
            (3, "control", "2026-05-01 09:00"),
            (4, "control", "2026-05-01 09:00"),
        ]
    )
    orders = _orders([(2, "2026-05-01 10:00", 9.0)])
    result = conversion_by_variant(assignments, orders)
    assert float(result.loc["control", "rate"]) == 0.25


def test_a_user_in_both_variants_is_left_out():
    assignments = _assignments(
        [
            (1, "control", "2026-05-01 09:00"),
            (1, "treatment", "2026-05-01 09:05"),
            (2, "control", "2026-05-01 09:10"),
            (3, "treatment", "2026-05-01 09:20"),
        ]
    )
    orders = _orders([(1, "2026-05-01 10:00", 30.0)])
    result = conversion_by_variant(assignments, orders)
    assert _counts(result) == {"control": (1, 0), "treatment": (1, 0)}


def test_a_repeat_assignment_counts_once():
    assignments = _assignments(
        [
            (1, "control", "2026-05-01 09:00"),
            (1, "control", "2026-05-02 09:00"),
            (2, "control", "2026-05-01 09:00"),
        ]
    )
    result = conversion_by_variant(assignments, _orders([]))
    assert _counts(result) == {"control": (2, 0)}


def test_the_first_assignment_starts_the_window():
    # Assigned twice to treatment, and ordered between the two assignments.
    assignments = _assignments(
        [(1, "treatment", "2026-05-01 09:00"), (1, "treatment", "2026-05-03 09:00")]
    )
    orders = _orders([(1, "2026-05-02 09:00", 25.0)])
    result = conversion_by_variant(assignments, orders)
    assert _counts(result) == {"treatment": (1, 1)}


def test_an_order_before_the_assignment_does_not_count():
    assignments = _assignments([(1, "control", "2026-05-02 09:00")])
    orders = _orders([(1, "2026-05-01 18:00", 25.0)])
    result = conversion_by_variant(assignments, orders)
    assert _counts(result) == {"control": (1, 0)}


def test_an_order_at_the_assignment_time_counts():
    assignments = _assignments([(1, "control", "2026-05-02 09:00")])
    orders = _orders([(1, "2026-05-02 09:00", 25.0)])
    result = conversion_by_variant(assignments, orders)
    assert _counts(result) == {"control": (1, 1)}


def test_several_orders_count_as_one_conversion():
    assignments = _assignments(
        [(1, "treatment", "2026-05-01 09:00"), (2, "treatment", "2026-05-01 09:00")]
    )
    orders = _orders(
        [(1, "2026-05-01 10:00", 12.0), (1, "2026-05-02 10:00", 14.0), (1, "2026-05-03 10:00", 8.0)]
    )
    result = conversion_by_variant(assignments, orders)
    assert _counts(result) == {"treatment": (2, 1)}


def test_a_user_with_no_orders_counts_in_users():
    assignments = _assignments(
        [(1, "control", "2026-05-01 09:00"), (2, "control", "2026-05-01 09:00")]
    )
    orders = _orders([(1, "2026-05-01 10:00", 12.0)])
    result = conversion_by_variant(assignments, orders)
    assert _counts(result) == {"control": (2, 1)}


def test_orders_from_users_not_in_the_test_are_ignored():
    assignments = _assignments([(1, "control", "2026-05-01 09:00")])
    orders = _orders([(7, "2026-05-01 10:00", 12.0)])
    result = conversion_by_variant(assignments, orders)
    assert _counts(result) == {"control": (1, 0)}


def test_the_inputs_are_not_changed():
    assignments = _assignments(
        [
            (1, "control", "2026-05-01 09:00"),
            (1, "control", "2026-05-02 09:00"),
            (2, "treatment", "2026-05-01 09:00"),
            (2, "control", "2026-05-01 09:30"),
        ]
    )
    orders = _orders([(1, "2026-05-01 10:00", 12.0)])
    before = (assignments.copy(), orders.copy())
    conversion_by_variant(assignments, orders)
    assert assignments.equals(before[0]) and list(assignments.columns) == list(before[0].columns)
    assert orders.equals(before[1]) and list(orders.columns) == list(before[1].columns)
