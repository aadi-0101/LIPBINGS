from decimal import Decimal

FREE_SHIPPING_THRESHOLD = Decimal("999.00")
SHIPPING_FEE = Decimal("79.00")


def cart_totals(items):
    """items: cart items that are available and not saved for later."""
    subtotal = sum((i.line_total for i in items), Decimal("0"))
    shipping = Decimal("0")
    if 0 < subtotal < FREE_SHIPPING_THRESHOLD:
        shipping = SHIPPING_FEE

    return {
        "subtotal": subtotal,
        "shipping": shipping,
        "total": subtotal + shipping,
        "free_ship_left": max(FREE_SHIPPING_THRESHOLD - subtotal, Decimal("0")),
        "progress": min(int(subtotal * 100 / FREE_SHIPPING_THRESHOLD), 100),
        "item_count": sum(i.quantity for i in items),
        "threshold": FREE_SHIPPING_THRESHOLD,
        "shipping_fee": SHIPPING_FEE,
    }