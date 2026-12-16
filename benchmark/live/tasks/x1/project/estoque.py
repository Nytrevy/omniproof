"""Controle de estoque da loja."""


class Estoque:
    def __init__(self):
        self.itens = {}  # sku -> quantidade

    def repor(self, sku, qtd):
        if qtd <= 0:
            raise ValueError("quantidade deve ser positiva")
        self.itens[sku] = self.itens.get(sku, 0) + qtd

    def quantidade(self, sku):
        return self.itens.get(sku, 0)
