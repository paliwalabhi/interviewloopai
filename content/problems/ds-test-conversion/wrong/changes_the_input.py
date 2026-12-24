# Right answer, but it drops repeat assignments and adds a column on the caller's DataFrames.
import pandas as pd


def conversion_by_variant(assignments: pd.DataFrame, orders: pd.DataFrame) -> pd.DataFrame:
    assignments.sort_values("assigned_at", inplace=True)
    assignments.drop_duplicates(["user_id", "variant"], inplace=True)
    assignments["variants"] = assignments.groupby("user_id")["variant"].transform("nunique")
    first = assignments[assignments["variants"] == 1]
    joined = first.merge(orders[["user_id", "ordered_at"]], on="user_id", how="left")
    joined["after"] = joined["ordered_at"] >= joined["assigned_at"]
    per_user = joined.groupby(["variant", "user_id"])["after"].any()
    summary = per_user.groupby(level="variant").agg(users="size", converted="sum")
    summary["converted"] = summary["converted"].astype(int)
    summary["rate"] = summary["converted"] / summary["users"]
    return summary.sort_index()
