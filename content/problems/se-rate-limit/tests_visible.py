def test_requests_up_to_the_limit_pass():
    assert admit([("a", 0), ("a", 1), ("a", 2)], 2, 10) == [True, True, False]


def test_each_client_has_its_own_limit():
    assert admit([("a", 0), ("b", 0), ("a", 1)], 1, 10) == [True, True, False]


def test_no_requests_gives_no_decisions():
    assert admit([], 3, 10) == []
