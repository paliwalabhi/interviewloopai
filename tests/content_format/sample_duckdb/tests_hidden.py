def test_ties_are_broken_by_name():
    loans = [("cy", "a"), ("ben", "b")]
    assert top_borrowers(loans, 2) == ["ben", "cy"]


def test_only_n_members_are_returned():
    loans = [("ana", "a"), ("ben", "b"), ("cy", "c")]
    assert len(top_borrowers(loans, 2)) == 2
