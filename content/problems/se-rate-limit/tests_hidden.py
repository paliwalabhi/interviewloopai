def test_the_first_requests_up_to_the_limit_pass():
    assert admit([("a", 0), ("a", 0), ("a", 0)], 2, 10) == [True, True, False]


def test_one_decision_per_request():
    requests = [("a", t) for t in range(7)] + [("b", t) for t in range(7, 12)]
    assert len(admit(requests, 2, 3)) == len(requests)


def test_a_request_exactly_one_window_later_passes():
    assert admit([("a", 0), ("a", 10)], 1, 10) == [True, True]


def test_a_request_just_inside_the_window_is_rejected():
    assert admit([("a", 0), ("a", 9)], 1, 10) == [True, False]


def test_rejected_requests_do_not_count():
    assert admit([("a", 0), ("a", 5), ("a", 10)], 1, 10) == [True, False, True]


def test_each_client_has_its_own_limit():
    requests = [("a", 0), ("b", 0), ("a", 1), ("b", 1)]
    assert admit(requests, 1, 10) == [True, True, False, False]


def test_the_window_slides_rather_than_resetting():
    # A fixed window of 10 seconds would reset at 10 and let the third request through.
    assert admit([("a", 8), ("a", 9), ("a", 11)], 2, 10) == [True, True, False]


def test_the_window_moves_forward():
    requests = [("a", 0), ("a", 5), ("a", 9), ("a", 10), ("a", 15)]
    assert admit(requests, 2, 10) == [True, True, False, True, True]


def test_a_limit_of_zero_rejects_everything():
    assert admit([("a", 0), ("b", 5)], 0, 10) == [False, False]


def test_no_requests_gives_no_decisions():
    assert admit([], 5, 60) == []


def test_a_long_run_lets_through_the_right_number():
    # One request a second for 100 seconds, at most 5 in any 10 seconds.
    decisions = admit([("a", t) for t in range(100)], 5, 10)
    assert sum(decisions) == 50 and decisions[:6] == [True] * 5 + [False]


def test_clients_far_apart_do_not_share_a_window():
    requests = [("a", 0), ("b", 100), ("a", 100), ("b", 101)]
    assert admit(requests, 1, 50) == [True, True, True, False]


def test_the_input_is_not_changed():
    requests = [("a", 0), ("b", 1), ("a", 2)]
    before = list(requests)
    admit(requests, 1, 10)
    assert requests == before
