import duckdb


def top_borrowers(loans: list[tuple[str, str]], n: int) -> list[str]:
    """The n members with the most loans, most first, ties by name."""
    con = duckdb.connect()
    con.execute("create table loans(member varchar, book varchar)")
    return []
