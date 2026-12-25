import uuid
from datetime import timedelta
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.addresses.models import Pincode
from apps.cart.pricing import cart_totals
from apps.inventory.services import OutOfStock, reserve

from .emails import send_confirmation
from .models import Order, OrderItem, OrderStatusHistory

COD_MAX_ORDER_VALUE = Decimal("5000.00")
COD_FEE = Decimal("40.00")
RESERVATION_MINUTES = 15
# Phone verification is not built yet.
COD_REQUIRES_PHONE_VERIFICATION = False


class OrderError(Exception):
    """A problem we can show to the customer."""


def place_order(user, cart, address, payment_method, idempotency_key):
    """Create an order from the user's cart. Safe to call twice with the same key."""
    try:
        return _create_order(user, cart, address, payment_method, idempotency_key)
    except IntegrityError:
        # Two requests with the same key arrived at the same moment: the second one
        # loses the race, so return the order that the first one created.
        existing = Order.objects.filter(idempotency_key=idempotency_key, user=user).first()
        if existing:
            return existing
        raise


@transaction.atomic
def _create_order(user, cart, address, payment_method, idempotency_key):
    # 1. Double click: the same key again gives back the first order.
    existing = Order.objects.filter(idempotency_key=idempotency_key).first()
    if existing:
        if existing.user_id != user.id:
            raise OrderError("Invalid request.")
        return existing

    # 2. Basic checks
    if payment_method not in ("cod", "online"):
        raise OrderError("Please choose a valid payment method.")
    if address.user_id != user.id:
        raise OrderError("Please choose a valid delivery address.")
    if cart.user_id != user.id:
        raise OrderError("Invalid cart.")

    # Always lock stock in the same order (by variant id), so two orders
    # never wait for each other in a circle.
    items = list(cart.items.filter(saved_for_later=False)
                 .select_related("variant__product").order_by("variant_id"))
    if not items:
        raise OrderError("Your cart is empty.")
    for i in items:
        if not i.is_available:
            raise OrderError(f"{i.variant.product.name} is no longer available. "
                             "Please remove it from your cart.")

    pin = Pincode.objects.filter(code=address.pincode, is_serviceable=True).first()
    if pin is None:
        raise OrderError("Sorry, we do not deliver to this pincode yet.")

    # 3. The server calculates the price (from the database, never from the browser)
    totals = cart_totals(items)
    cod_fee = Decimal("0")
    if payment_method == "cod":
        if not pin.cod_available:
            raise OrderError("Cash on Delivery is not available for this pincode.")
        if totals["total"] > COD_MAX_ORDER_VALUE:
            raise OrderError("Cash on Delivery is available only for orders up to Rs. 5,000.")
        if COD_REQUIRES_PHONE_VERIFICATION and not user.is_phone_verified:
            raise OrderError("Please verify your phone number to use Cash on Delivery.")
        cod_fee = COD_FEE
    grand_total = totals["total"] + cod_fee

    # 4. Create the order
    now = timezone.now()
    is_cod = payment_method == "cod"
    order = Order.objects.create(
        order_number=f"TMP-{uuid.uuid4().hex[:12]}",       # replaced just below
        idempotency_key=idempotency_key,
        user=user,
        shipping_address={
            "name": address.full_name, "phone": address.phone,
            "line1": address.line1, "line2": address.line2, "landmark": address.landmark,
            "city": address.city, "state": address.state, "pincode": address.pincode,
        },
        subtotal=totals["subtotal"],
        shipping_fee=totals["shipping"],
        cod_fee=cod_fee,
        grand_total=grand_total,
        payment_method=payment_method,
        status="CONFIRMED" if is_cod else "PENDING_PAYMENT",
        reserved_until=None if is_cod else now + timedelta(minutes=RESERVATION_MINUTES),
    )
    order.order_number = f"LB-{now.year}-{order.pk:06d}"
    order.save(update_fields=["order_number"])

    if is_cod:                                            # sent only if everything below succeeds
        transaction.on_commit(lambda: send_confirmation(order), robust=True)

    # 5. Reserve stock and save a snapshot of every item
    for item in items:
        v = item.variant
        try:
            warehouse_id = reserve(v.id, item.quantity)
        except OutOfStock:
            raise OrderError(f"Sorry, {v.product.name} is out of stock.")
        OrderItem.objects.create(
            order=order, variant=v, warehouse_id=warehouse_id,
            product_name=v.product.name, sku=v.sku, unit_price=v.selling_price,
            quantity=item.quantity, line_total=v.selling_price * item.quantity)

    OrderStatusHistory.objects.create(order=order, from_status="", to_status=order.status,
                                      note="Order placed")
    cart.items.filter(saved_for_later=False).delete()      # items saved for later stay
    return order