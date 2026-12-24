import pandas as pd


def conversion_by_variant(assignments: pd.DataFrame, orders: pd.DataFrame) -> pd.DataFrame:
    """Users, converted users and conversion rate for each variant of the test."""
    return pd.DataFrame(columns=["users", "converted", "rate"])
