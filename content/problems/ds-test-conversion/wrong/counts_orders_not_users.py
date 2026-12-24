# Counts the orders placed after assignment, so a user with three orders counts three times.
import pandas as pd


def conversion_by_variant(assignments: pd.DataFrame, orders: pd.DataFrame) -> pd.DataFrame:
    first = assignments.groupby(["user_id", "variant"], as_index=False)["assigned_at"].min()
    first = first[first.groupby("user_id")["variant"].transform("nunique") == 1]
    joined = first.merge(orders[["user_id", "ordered_at"]], on="user_id", how="left")
    joined["after"] = joined["ordered_at"] >= joined["assigned_at"]
    summary = joined.groupby("variant").agg(
        users=("user_id", "nunique"), converted=("after", "sum")
    )
    summary["converted"] = summary["converted"].astype(int)
    summary["rate"] = summary["converted"] / summary["users"]
    return summary.sort_index()
