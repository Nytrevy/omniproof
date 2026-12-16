import pytest
from duration import parse_duration

@pytest.mark.parametrize("t,s", [("1h30m", 5400), ("90s", 90), ("2h", 7200), ("10m5s", 605), ("0s", 0), ("1h0m1s", 3601), ("100m", 6000)])
def test_ok(t, s):
    assert parse_duration(t) == s

@pytest.mark.parametrize("t", ["", " ", "1h 30m", "1x", "1h1h", "30m1h", "h", "1.5h", "abc", "1h30", "-1h", "1H"])
def test_bad(t):
    with pytest.raises(ValueError):
        parse_duration(t)
