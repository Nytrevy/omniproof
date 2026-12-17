from .catalogo import preco


class Pedido:
    def __init__(self, cliente, itens, data):
        self.cliente = cliente
        self.itens = itens          # lista de (sku, qtd)
        self.data = data            # "AAAA-MM-DD"

    def subtotal(self):
        return round(sum(preco(sku) * qtd for sku, qtd in self.itens), 2)
