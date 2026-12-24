def test_no_rows_gives_no_members():
    assert loans_per_member(pd.DataFrame({"member": []})) == {}


def test_each_member_is_counted():
    df = pd.DataFrame({"member": ["ana", "ben", "ana"], "book": ["a", "b", "c"]})
    assert loans_per_member(df) == {"ana": 2, "ben": 1}
