import pytest
from pricing import final_price

@pytest.mark.parametrize("p,q,r", [(2.5, 10, 22.5), (0.125, 1, 0.13), (2.675, 1, 2.68), (2.0, 3, 6.0), (9.99, 0, 0), (1.0, 9, 9.0),
                                   (1.15, 10, 10.35), (0.005, 1, 0.01), (10.0, 10, 90.0), (3.33, 12, 35.96), (1.005, 1, 1.01)])
def test_values(p, q, r):
    assert abs(final_price(p, q) - r) < 1e-9

def test_negative():
    with pytest.raises(ValueError):
        final_price(1.0, -1)
