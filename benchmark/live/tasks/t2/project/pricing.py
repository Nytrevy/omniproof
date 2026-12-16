def final_price(price, qty):
    """Total price for qty units, in currency units with 2 decimals."""
    if qty < 0:
        raise ValueError("qty must be >= 0")
    return round(price * qty, 2)
