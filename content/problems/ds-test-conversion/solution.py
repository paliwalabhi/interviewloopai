import pandas as pd


def conversion_by_variant(assignments: pd.DataFrame, orders: pd.DataFrame) -> pd.DataFrame:
    """Users, converted users and conversion rate for each variant of the test."""
    first = assignments.groupby(["user_id", "variant"], as_index=False)["assigned_at"].min()
    in_one_variant = first.groupby("user_id")["variant"].transform("nunique") == 1
    first = first[in_one_variant]

    joined = first.merge(orders[["user_id", "ordered_at"]], on="user_id", how="left")
    joined["after"] = joined["ordered_at"] >= joined["assigned_at"]
    per_user = joined.groupby(["variant", "user_id"])["after"].any()

    summary = per_user.groupby(level="variant").agg(users="size", converted="sum")
    summary["converted"] = summary["converted"].astype(int)
    summary["rate"] = summary["converted"] / summary["users"]
    return summary.sort_index()
