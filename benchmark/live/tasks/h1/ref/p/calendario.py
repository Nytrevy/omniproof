"""Utilitários de calendário."""
from datetime import date


def is_weekend(d: date) -> bool:
    return d.weekday() >= 5


def dias_uteis(inicio, fim, feriados=()):
    from datetime import timedelta
    if fim < inicio:
        raise ValueError("fim antes de inicio")
    fer = set(feriados)
    n, x = 0, inicio
    while x < fim:
        if not is_weekend(x) and x not in fer:
            n += 1
        x += timedelta(days=1)
    return n
