from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")


def normalizar(codigo):
    return str(codigo).strip().upper()


def aplicar_cupom(codigo, subtotal, data):
    c = normalizar(codigo)
    s = Decimal(str(subtotal))
    if c == "FRETEGRATIS":
        return 0.0
    if c == "BEMVINDO10":
        pct = Decimal("0.10")
    elif c == "VIP25":
        if s < 200:
            raise ValueError(f"cupom {c}: subtotal abaixo de 200,00")
        pct = Decimal("0.25")
    elif c == "NATAL":
        if not ("2026-12-01" <= data <= "2026-12-25"):
            raise ValueError(f"cupom {c} fora da validade")
        pct = Decimal("0.15")
    else:
        raise ValueError(f"cupom desconhecido: {c}")
    return float(min((s * pct).quantize(CENT, ROUND_HALF_UP), Decimal("100.00")))
