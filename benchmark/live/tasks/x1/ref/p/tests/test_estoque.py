import pytest

from estoque import Estoque


def test_repor_soma():
    e = Estoque()
    e.repor("A1", 5)
    e.repor("A1", 3)
    assert e.quantidade("A1") == 8


def test_repor_invalido():
    with pytest.raises(ValueError):
        Estoque().repor("A1", 0)


def test_quantidade_desconhecido():
    assert Estoque().quantidade("ZZ") == 0
