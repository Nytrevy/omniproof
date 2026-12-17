import math

BASE = {"SP": 10.0, "RJ": 12.0, "MG": 12.0}


def frete(uf, peso):
    """Frete em reais para a UF e o peso em kg: base da UF (20,00 fora da tabela) + 2,00 por kg acima de 5 kg."""
    base = BASE.get(uf, 20.0)
    if peso > 5:
        base += 2.0 * math.ceil(peso - 5)
    return base
