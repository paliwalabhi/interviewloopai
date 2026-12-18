def count(text):
    return len(text.split())


def msg(role, n, pinned=False, call_id=None):
    return Message(role, " ".join(["w"] * n), pinned, call_id)


def test_empty_list():
    assert fit_messages([], 10, count) == []


def test_everything_fits():
    msgs = [msg("user", 3), msg("assistant", 4), msg("user", 2)]
    assert fit_messages(msgs, 100, count) == msgs


def test_drops_oldest_first():
    first, second, third = msg("user", 3), msg("assistant", 4), msg("user", 3)
    assert fit_messages([first, second, third], 9, count) == [second, third]


def test_keeps_the_last_user_message():
    msgs = [msg("user", 3), msg("assistant", 3), msg("user", 3), msg("assistant", 3)]
    assert fit_messages(msgs, 3, count) == [msgs[2]]
