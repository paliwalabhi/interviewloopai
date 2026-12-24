def test_counts_are_plain_ints():
    df = pd.DataFrame({"member": ["cy"]})
    assert all(type(n) is int for n in loans_per_member(df).values())
