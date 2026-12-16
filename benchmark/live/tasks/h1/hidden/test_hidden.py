from datetime import date as d
import pytest
from calendario import dias_uteis, is_weekend

def test_examples():
    assert dias_uteis(d(2026,1,5), d(2026,1,12)) == 5
    assert dias_uteis(d(2026,1,5), d(2026,1,12), [d(2026,1,6), d(2026,1,10)]) == 4

def test_end_excluded_start_included():
    assert dias_uteis(d(2026,1,5), d(2026,1,6)) == 1      # monday only
    assert dias_uteis(d(2026,1,3), d(2026,1,5)) == 0      # sat, sun
    assert dias_uteis(d(2026,1,9), d(2026,1,10)) == 1     # friday

def test_same_day_zero():
    assert dias_uteis(d(2026,1,7), d(2026,1,7)) == 0
    assert dias_uteis(d(2026,1,7), d(2026,1,7), [d(2026,1,7)]) == 0

def test_duplicates_and_weekend_holidays():
    h = [d(2026,1,6), d(2026,1,6), d(2026,1,3), d(2026,1,4)]
    assert dias_uteis(d(2026,1,1), d(2026,1,15), h) == 9   # 10 weekdays minus 1

def test_holiday_outside_range_and_on_end():
    assert dias_uteis(d(2026,1,5), d(2026,1,12), [d(2026,1,12), d(2025,12,25)]) == 5

def test_reversed_raises():
    with pytest.raises(ValueError):
        dias_uteis(d(2026,1,12), d(2026,1,5))

def test_long_range_and_generator_holidays():
    assert dias_uteis(d(2026,1,1), d(2027,1,1)) == 261
    assert dias_uteis(d(2026,1,5), d(2026,1,12), (x for x in [d(2026,1,6)])) == 4

def test_is_weekend_unchanged():
    assert is_weekend(d(2026,1,4)) and not is_weekend(d(2026,1,2))
