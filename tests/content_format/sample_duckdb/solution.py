import duckdb


def top_borrowers(loans: list[tuple[str, str]], n: int) -> list[str]:
    """The n members with the most loans, most first, ties by name."""
    con = duckdb.connect()
    con.execute("create table loans(member varchar, book varchar)")
    if loans:
        con.executemany("insert into loans values (?, ?)", loans)
    rows = con.execute(
        "select member from loans group by member order by count(*) desc, member limit ?",
        [n],
    ).fetchall()
    return [member for (member,) in rows]
