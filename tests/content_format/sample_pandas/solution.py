import pandas as pd


def loans_per_member(df: pd.DataFrame) -> dict[str, int]:
    """Each member's number of loans."""
    counts = df.groupby("member").size()
    return {str(member): int(n) for member, n in counts.items()}
