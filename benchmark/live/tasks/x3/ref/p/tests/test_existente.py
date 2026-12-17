import pytest
from loja.pedido import Pedido
from loja.frete import frete
from loja.relatorio import linha


def test_subtotal():
    assert Pedido("ana", [("CAMISA", 2), ("MEIA", 1)], "2026-01-10").subtotal() == 132.30


def test_frete():
    assert frete("SP", 1) == 10.0
    assert frete("BA", 7.5) == 26.0


def test_linha():
    assert linha(Pedido("bia", [("BONE", 1)], "2026-01-10")) == "bia;45.00"


def test_sku_desconhecido():
    with pytest.raises(KeyError):
        Pedido("x", [("NADA", 1)], "2026-01-10").subtotal()
