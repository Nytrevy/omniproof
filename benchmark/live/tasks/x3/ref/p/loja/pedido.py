from decimal import ROUND_HALF_UP, Decimal

from .catalogo import preco
from .cupons import aplicar_cupom, normalizar
from .frete import frete

CENT = Decimal("0.01")


class Pedido:
    def __init__(self, cliente, itens, data):
        self.cliente = cliente
        self.itens = itens          # lista de (sku, qtd)
        self.data = data            # "AAAA-MM-DD"

    def subtotal(self):
        for _sku, qtd in self.itens:
            if isinstance(qtd, bool) or not isinstance(qtd, int) or qtd <= 0:
                raise ValueError(f"quantidade inválida: {qtd!r}")
        return round(sum(preco(sku) * qtd for sku, qtd in self.itens), 2)

    def partes(self, uf, cupom=None):
        sub = Decimal(str(self.subtotal()))
        desc = Decimal(str(aplicar_cupom(cupom, float(sub), self.data))) if cupom is not None else Decimal(0)
        peso = sum(q for _s, q in self.itens) * 0.5
        if (cupom is not None and normalizar(cupom) == "FRETEGRATIS") or sub - desc >= 300:
            fr = Decimal(0)
        else:
            fr = Decimal(str(frete(uf, peso)))
        total = (sub - desc + fr).quantize(CENT, ROUND_HALF_UP)
        return sub, desc, fr, total

    def total(self, uf, cupom=None):
        return float(self.partes(uf, cupom)[3])
