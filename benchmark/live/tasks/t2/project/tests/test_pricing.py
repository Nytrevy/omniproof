import pytest
from pricing import final_price


def test_simple():
    assert final_price(2.0, 3) == 6.0


def test_zero():
    assert final_price(9.99, 0) == 0


def test_negative_qty():
    with pytest.raises(ValueError):
        final_price(1.0, -1)
