# Counts assignment rows, so a user assigned twice to a variant counts twice in users.
import pandas as pd


def conversion_by_variant(assignments: pd.DataFrame, orders: pd.DataFrame) -> pd.DataFrame:
    variants = assignments.groupby("user_id")["variant"].transform("nunique")
    rows = assignments[variants == 1]
    first = rows.groupby("user_id")["assigned_at"].min().rename("first_at")
    rows = rows.join(first, on="user_id")
    after = orders.merge(rows[["user_id", "first_at"]].drop_duplicates(), on="user_id")
    buyers = set(after.loc[after["ordered_at"] >= after["first_at"], "user_id"])
    converted = rows.drop_duplicates("user_id").assign(
        converted=lambda f: f["user_id"].isin(buyers)
    )
    summary = pd.DataFrame(
        {
            "users": rows.groupby("variant").size(),
            "converted": converted.groupby("variant")["converted"].sum().astype(int),
        }
    )
    summary["rate"] = summary["converted"] / summary["users"]
    return summary.sort_index()
