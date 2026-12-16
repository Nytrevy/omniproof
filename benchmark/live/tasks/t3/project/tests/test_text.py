from text import normalize_spaces


def test_normalize_spaces():
    assert normalize_spaces("  a   b ") == "a b"
