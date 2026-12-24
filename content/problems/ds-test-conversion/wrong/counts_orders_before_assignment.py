# Counts any order by the user, even one placed before they were assigned.
import pandas as pd


def conversion_by_variant(assignments: pd.DataFrame, orders: pd.DataFrame) -> pd.DataFrame:
    first = assignments.groupby(["user_id", "variant"], as_index=False)["assigned_at"].min()
    first = first[first.groupby("user_id")["variant"].transform("nunique") == 1]
    buyers = set(orders["user_id"])
    first["converted"] = first["user_id"].isin(buyers)
    summary = first.groupby("variant").agg(
        users=("user_id", "size"), converted=("converted", "sum")
    )
    summary["converted"] = summary["converted"].astype(int)
    summary["rate"] = summary["converted"] / summary["users"]
    return summary.sort_index()
