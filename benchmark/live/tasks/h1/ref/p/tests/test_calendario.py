from datetime import date

from calendario import is_weekend


def test_weekend():
    assert is_weekend(date(2026, 1, 3)) and not is_weekend(date(2026, 1, 5))
