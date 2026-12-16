import copy
import pytest
from estoque import Estoque

def novo(**k):
    e = Estoque()
    for s, q in k.items():
        e.repor(s, q)
    return e

def test_normaliza_tudo():
    e = Estoque(); e.repor(" a1 ", 2)
    assert e.quantidade("A1") == 2 and e.quantidade(" a1") == 2
    r = e.processar_pedido([(" a1", 1)])
    assert r == {"atendido": {"A1": 1}, "pendente": {}} and e.quantidade("a1") == 1

def test_repetido_somado():
    e = novo(B2=10)
    assert e.processar_pedido([("B2", 3), ("b2 ", 4)]) == {"atendido": {"B2": 7}, "pendente": {}}
    assert e.quantidade("B2") == 3

@pytest.mark.parametrize("q", [0, -1, 1.5, "2", True, None])
def test_qtd_invalida_tudo_ou_nada(q):
    e = novo(C3=5)
    with pytest.raises(ValueError):
        e.processar_pedido([("C3", 2), ("D4", 1), ("C3", q)])
    assert e.quantidade("C3") == 5 and e.pendencias == {}

def test_desconhecido_e_falta():
    e = novo(E5=2)
    r = e.processar_pedido([("E5", 5), ("X9", 3)])
    assert r == {"atendido": {"E5": 2}, "pendente": {"E5": 3, "X9": 3}}
    assert e.quantidade("E5") == 0 and "E5" in e.itens and e.itens["E5"] == 0

def test_sem_zeros_no_retorno():
    e = novo(F6=1)
    r = e.processar_pedido([("G7", 2)])
    assert r == {"atendido": {}, "pendente": {"G7": 2}}

def test_pendencias_acumulam():
    e = Estoque()
    e.processar_pedido([("H8", 2)]); e.processar_pedido([("h8", 3)])
    assert e.pendencias == {"H8": 5}

def test_repor_atende_pendencias():
    e = Estoque(); e.processar_pedido([("J1", 4)])
    assert e.repor("j1", 3) == 3 and e.pendencias == {"J1": 1} and e.quantidade("J1") == 0
    assert e.repor("J1", 5) == 1 and "J1" not in e.pendencias and e.quantidade("J1") == 4
    assert e.repor("J1", 2) == 0 and e.quantidade("J1") == 6

def test_vazio():
    e = novo(K2=1)
    assert e.processar_pedido([]) == {"atendido": {}, "pendente": {}}
    assert e.quantidade("K2") == 1 and e.pendencias == {}

def test_nao_altera_lista():
    e = novo(L3=5); p = [("l3", 2), ("L3", 1)]; c = copy.deepcopy(p)
    e.processar_pedido(p); assert p == c

def test_repor_invalido_continua():
    for q in (0, -3):
        with pytest.raises(ValueError):
            Estoque().repor("A", q)

def test_pendencias_existe_desde_o_inicio():
    assert Estoque().pendencias == {}
