PRECOS = {
    "CAMISA": 59.90,
    "CALCA": 129.90,
    "MEIA": 12.50,
    "BONE": 45.00,
    "TENIS": 299.99,
}


def preco(sku):
    """Preço unitário em reais. SKU desconhecido -> KeyError."""
    return PRECOS[sku]
