def linha(pedido):
    return f"{pedido.cliente};{pedido.subtotal():.2f}"


def linha_total(pedido, uf, cupom=None):
    sub, desc, fr, total = pedido.partes(uf, cupom)
    return f"{pedido.cliente};{sub:.2f};{desc:.2f};{fr:.2f};{total:.2f}"
