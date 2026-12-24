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


def test_one_row_per_variant_with_three_columns():
    assignments = _assignments(
        [(1, "control", "2026-05-01 09:00"), (2, "treatment", "2026-05-01 09:00")]
    )
    result = conversion_by_variant(assignments, _orders([]))
    assert list(result.index) == ["control", "treatment"]
    assert list(result.columns) == ["users", "converted", "rate"]


def test_users_and_conversions_are_counted():
    assignments = _assignments(
        [
            (1, "control", "2026-05-01 09:00"),
            (2, "control", "2026-05-01 10:00"),
            (3, "treatment", "2026-05-01 11:00"),
        ]
    )
    orders = _orders([(1, "2026-05-02 12:00", 30.0), (3, "2026-05-01 12:00", 18.5)])
    result = conversion_by_variant(assignments, orders)
    assert result.loc["control", "users"] == 2 and result.loc["control", "converted"] == 1
    assert result.loc["treatment", "users"] == 1 and result.loc["treatment", "converted"] == 1


def test_rate_is_converted_over_users():
    assignments = _assignments(
        [
            (1, "control", "2026-05-01 09:00"),
            (2, "control", "2026-05-01 09:00"),
            (3, "treatment", "2026-05-01 09:00"),
        ]
    )
    orders = _orders([(1, "2026-05-01 10:00", 12.0)])
    result = conversion_by_variant(assignments, orders)
    assert result.loc["control", "rate"] == 0.5
    assert result.loc["treatment", "rate"] == 0.0
