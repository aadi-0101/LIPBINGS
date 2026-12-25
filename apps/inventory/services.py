from django.db import transaction
from django.db.models import F

from .models import Stock, StockMovement


class OutOfStock(Exception):
    pass


@transaction.atomic
def reserve(variant_id, qty):
    """Hold `qty` pieces for an order. Returns the id of the warehouse they come from."""
    if qty < 1:
        raise ValueError("Quantity must be at least 1.")

    # select_for_update: while this transaction runs, nobody else can change these rows.
    stock = (Stock.objects.select_for_update(of=("self",))
             .filter(variant_id=variant_id, warehouse__is_active=True,
                     quantity_on_hand__gte=F("quantity_reserved") + qty)
             .order_by("-quantity_on_hand", "id")
             .first())
    if stock is None:
        raise OutOfStock(f"Not enough stock for variant {variant_id}.")

    Stock.objects.filter(pk=stock.pk).update(quantity_reserved=F("quantity_reserved") + qty)
    return stock.warehouse_id


@transaction.atomic
def release(variant_id, warehouse_id, qty):
    """Give reserved pieces back (payment failed, order cancelled)."""
    Stock.objects.filter(variant_id=variant_id, warehouse_id=warehouse_id).update(
        quantity_reserved=F("quantity_reserved") - qty)


@transaction.atomic
def ship(variant_id, warehouse_id, qty, reference="", user=None):
    """Pieces leave the warehouse: on_hand and reserved both go down, ledger entry written."""
    Stock.objects.filter(variant_id=variant_id, warehouse_id=warehouse_id).update(
        quantity_on_hand=F("quantity_on_hand") - qty,
        quantity_reserved=F("quantity_reserved") - qty)
    StockMovement.objects.create(variant_id=variant_id, warehouse_id=warehouse_id,
                                 change=-qty, reason="sale", reference=reference,
                                 created_by=user)