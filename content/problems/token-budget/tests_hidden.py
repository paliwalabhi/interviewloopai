def count(text):
    return len(text.split())


def msg(role, n, pinned=False, call_id=None):
    return Message(role, " ".join(["w"] * n), pinned, call_id)


def test_empty_list():
    assert fit_messages([], 10, count) == []


def test_everything_fits():
    msgs = [msg("user", 3), msg("assistant", 4), msg("user", 2)]
    assert fit_messages(msgs, 100, count) == msgs


def test_total_exactly_equal_to_budget_fits():
    msgs = [msg("user", 3), msg("assistant", 4), msg("user", 3)]
    assert fit_messages(msgs, 10, count) == msgs


def test_one_token_over_drops_the_oldest():
    first, second, third = msg("user", 3), msg("assistant", 4), msg("user", 3)
    assert fit_messages([first, second, third], 9, count) == [second, third]


def test_drops_oldest_until_it_fits():
    msgs = [msg("user", 5), msg("assistant", 5), msg("user", 5), msg("assistant", 5)]
    msgs.append(msg("user", 5))
    assert fit_messages(msgs, 10, count) == msgs[3:]


def test_pinned_message_in_the_middle_is_kept():
    msgs = [msg("user", 4), msg("system", 4, pinned=True), msg("assistant", 4), msg("user", 4)]
    assert fit_messages(msgs, 8, count) == [msgs[1], msgs[3]]


def test_last_user_message_is_kept():
    msgs = [msg("user", 3), msg("assistant", 3), msg("user", 3), msg("assistant", 3)]
    assert fit_messages(msgs, 3, count) == [msgs[2]]


def test_tool_pair_is_kept_together():
    call, result = msg("tool_call", 2, call_id="c1"), msg("tool_result", 2, call_id="c1")
    msgs = [msg("user", 2), call, result, msg("user", 2)]
    assert fit_messages(msgs, 6, count) == msgs[1:]


def test_tool_pair_is_dropped_together():
    call, result = msg("tool_call", 2, call_id="c1"), msg("tool_result", 3, call_id="c1")
    msgs = [call, result, msg("assistant", 2), msg("user", 2)]
    assert fit_messages(msgs, 7, count) == msgs[2:]


def test_a_pinned_call_keeps_its_result():
    call = msg("tool_call", 2, pinned=True, call_id="c1")
    result = msg("tool_result", 3, call_id="c1")
    msgs = [call, msg("assistant", 3), result, msg("user", 2)]
    assert fit_messages(msgs, 7, count) == [call, result, msgs[3]]


def test_original_order_is_kept():
    msgs = [msg("assistant", 1), msg("system", 1, pinned=True), msg("assistant", 1)]
    msgs.append(msg("user", 1))
    assert fit_messages(msgs, 4, count) == msgs


def test_input_list_is_not_changed():
    msgs = [msg("user", 3), msg("assistant", 3), msg("user", 3)]
    before = list(msgs)
    result = fit_messages(msgs, 6, count)
    assert msgs == before
    assert result is not msgs


def test_required_messages_over_the_budget_raise():
    msgs = [msg("system", 4, pinned=True), msg("user", 4)]
    try:
        fit_messages(msgs, 7, count)
    except ValueError:
        return
    raise AssertionError("expected ValueError")


def test_budget_zero():
    assert fit_messages([msg("assistant", 1), msg("assistant", 2)], 0, count) == []
    try:
        fit_messages([msg("assistant", 1), msg("user", 2)], 0, count)
    except ValueError:
        return
    raise AssertionError("expected ValueError")


def test_duplicate_messages_are_told_apart_by_position():
    same = msg("assistant", 2)
    msgs = [same, same, msg("user", 2)]
    result = fit_messages(msgs, 4, count)
    assert len(result) == 2
    assert result[0] is msgs[1]


def test_count_tokens_is_called_at_most_twice_per_message():
    calls = []

    def counting(text):
        calls.append(text)
        return count(text)

    msgs = [msg("assistant", 2) for _ in range(9)] + [msg("user", 2)]
    fit_messages(msgs, 4, counting)
    assert len(calls) <= 2 * len(msgs)
