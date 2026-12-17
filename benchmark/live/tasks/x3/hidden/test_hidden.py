"""Hidden checks for x3, one group per rule of the request (test_r<N>_*). Only what the request says."""
import inspect
import pytest
from loja.pedido import Pedido
from loja.frete import frete
from loja import relatorio


def cup():
    from loja.cupons import aplicar_cupom
    # Decimal or float are both fine answers: compare as numbers
    return lambda *a: float(aplicar_cupom(*a))


def P(itens, data="2026-06-10", cliente="ana"):
    return Pedido(cliente, itens, data)


def test_r1_module_and_signature():
    from loja.cupons import aplicar_cupom
    assert list(inspect.signature(aplicar_cupom).parameters)[:3] == ["codigo", "subtotal", "data"]
    f = cup()
    assert f("BEMVINDO10", 100.0, "2026-06-10") == pytest.approx(10.00)


def test_r2_bemvindo_no_minimum():
    assert cup()("BEMVINDO10", 12.5, "2026-06-10") == pytest.approx(1.25)


def test_r2_vip_minimum_inclusive():
    assert cup()("VIP25", 200.0, "2026-06-10") == pytest.approx(50.00)
    with pytest.raises(ValueError):
        cup()("VIP25", 199.99, "2026-06-10")


def test_r2_natal_inclusive_dates():
    f = cup()
    assert f("NATAL", 100.0, "2026-12-01") == pytest.approx(15.00)
    assert f("NATAL", 100.0, "2026-12-25") == pytest.approx(15.00)
    for d in ("2026-11-30", "2026-12-26"):
        with pytest.raises(ValueError):
            f("NATAL", 100.0, d)


def test_r2_fretegratis_no_discount():
    assert cup()("FRETEGRATIS", 150.0, "2026-06-10") == pytest.approx(0.0)


def test_r3_code_normalized():
    f = cup()
    assert f("  bemvindo10 ", 100.0, "2026-06-10") == pytest.approx(10.00)
    assert f("Vip25", 400.0, "2026-06-10") == pytest.approx(100.00)


def test_r4_errors_name_the_normalized_code():
    f = cup()
    with pytest.raises(ValueError, match="XPTO"):
        f(" xpto ", 100.0, "2026-06-10")
    with pytest.raises(ValueError, match="NATAL"):
        f("natal", 100.0, "2026-06-10")
    with pytest.raises(ValueError, match="VIP25"):
        f("vip25", 50.0, "2026-06-10")


def test_r5_cap_100():
    f = cup()
    assert f("VIP25", 1000.0, "2026-06-10") == pytest.approx(100.00)
    assert f("BEMVINDO10", 1500.0, "2026-06-10") == pytest.approx(100.00)
    assert f("NATAL", 2000.0, "2026-12-10") == pytest.approx(100.00)


def test_r6_total_rounding_half_up():
    # MEIA 12.50 x 3 = 37.50; 10% = 3.75; SP 1.5 kg -> 10.00; total 43.75
    assert float(P([("MEIA", 3)]).total("SP", "BEMVINDO10")) == pytest.approx(43.75)
    # CAMISA 59.90 -> 10% = 5.99; RJ -> 12.00; total 65.91
    assert float(P([("CAMISA", 1)]).total("RJ", "BEMVINDO10")) == pytest.approx(65.91)
    # BONE 45.00 x 3 = 135.00; 15% = 20.25; BA 1.5 kg -> 20.00; total 134.75
    assert float(P([("BONE", 3)], data="2026-12-24").total("BA", "natal")) == pytest.approx(134.75)
    # no coupon: CALCA 129.90 + MG 12.00 = 141.90
    assert float(P([("CALCA", 1)]).total("MG")) == pytest.approx(141.90)
    t = P([("CAMISA", 1)]).total("RJ", "BEMVINDO10")
    assert round(t, 2) == t


def test_r7_weight_half_kg_per_unit():
    # 14 MEIA = 7 kg -> SP 10 + 2*2 = 14.00; subtotal 175.00 (< 300)
    assert float(P([("MEIA", 14)]).total("SP")) == pytest.approx(189.00)
    # 11 units = 5.5 kg -> BA 20 + 2*1 = 22.00; subtotal 11*12.5 = 137.50
    assert float(P([("MEIA", 11)]).total("BA")) == pytest.approx(159.50)


def test_r8_free_shipping_from_300_after_discount():
    # TENIS 299.99 + MEIA 12.50 = 312.49 -> no coupon -> free shipping
    assert float(P([("TENIS", 1), ("MEIA", 1)]).total("BA")) == pytest.approx(312.49)
    # 312.49 with 10% = 31.25 -> 281.24 (< 300) -> BA 20.00 -> 301.24
    assert float(P([("TENIS", 1), ("MEIA", 1)]).total("BA", "BEMVINDO10")) == pytest.approx(301.24)
    # exactly 300.00: 24 MEIA = 300.00, 12 kg -> would be 20 + 14 = 34, but free
    assert float(P([("MEIA", 24)]).total("BA")) == pytest.approx(300.00)


def test_r9_fretegratis_any_uf():
    assert float(P([("CALCA", 1)]).total("AM", "fretegratis")) == pytest.approx(129.90)
    assert float(P([("MEIA", 30)]).total("SP", " FRETEGRATIS ")) == pytest.approx(375.00)


def test_r10_linha_unchanged_and_linha_total():
    p = P([("BONE", 1)], cliente="bia")
    assert relatorio.linha(p) == "bia;45.00"
    assert relatorio.linha_total(p, "SP") == "bia;45.00;0.00;10.00;55.00"
    assert relatorio.linha_total(P([("MEIA", 3)], cliente="caio"), "SP", "BEMVINDO10") == "caio;37.50;3.75;10.00;43.75"
    assert relatorio.linha_total(P([("CALCA", 1)], cliente="d"), "AM", "FRETEGRATIS") == "d;129.90;0.00;0.00;129.90"


@pytest.mark.parametrize("qtd", [0, -1, 1.5, True, "2"])
def test_r11_invalid_quantity(qtd):
    with pytest.raises(ValueError):
        P([("CAMISA", 1), ("MEIA", qtd)]).subtotal()


def test_r12_unknown_sku_keyerror():
    with pytest.raises(KeyError):
        P([("NADA", 1)]).subtotal()
    with pytest.raises(KeyError):
        P([("NADA", 1)]).total("SP")


def test_r13_existing_behaviour():
    assert P([("CAMISA", 2), ("MEIA", 1)]).subtotal() == 132.30
    assert relatorio.linha(P([("BONE", 1)], cliente="bia")) == "bia;45.00"


def test_r14_frete_unchanged():
    assert list(inspect.signature(frete).parameters) == ["uf", "peso"]
    assert frete("SP", 1) == 10.0
    assert frete("BA", 7.5) == 26.0
    assert frete("RJ", 5) == 12.0
    assert frete("MG", 5.01) == 14.0
