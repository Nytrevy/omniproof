"""Controle de estoque da loja."""


def _n(sku):
    return str(sku).strip().upper()


class Estoque:
    def __init__(self):
        self.itens = {}
        self.pendencias = {}

    def repor(self, sku, qtd):
        if qtd <= 0:
            raise ValueError("quantidade deve ser positiva")
        sku = _n(sku)
        usado = min(qtd, self.pendencias.get(sku, 0))
        if usado:
            self.pendencias[sku] -= usado
            if not self.pendencias[sku]:
                del self.pendencias[sku]
        self.itens[sku] = self.itens.get(sku, 0) + qtd - usado
        return usado

    def quantidade(self, sku):
        return self.itens.get(_n(sku), 0)

    def processar_pedido(self, pedido):
        soma = {}
        for sku, q in pedido:
            if type(q) is not int or q <= 0:
                raise ValueError("qtd invalida")
            soma[_n(sku)] = soma.get(_n(sku), 0) + q
        at, pe = {}, {}
        for sku, q in soma.items():
            tem = self.itens.get(sku, 0)
            dar = min(tem, q)
            if dar:
                self.itens[sku] = tem - dar
                at[sku] = dar
            if q - dar:
                pe[sku] = q - dar
                self.pendencias[sku] = self.pendencias.get(sku, 0) + q - dar
        return {"atendido": at, "pendente": pe}
