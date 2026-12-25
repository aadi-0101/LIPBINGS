
import uuid

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from apps.addresses.models import Address, Pincode
from apps.cart.pricing import cart_totals
from apps.cart.services import get_cart
from apps.payments import gateway

from .models import Order
from .services import (
    COD_FEE,
    COD_MAX_ORDER_VALUE,
    OrderError,
    place_order,
)

ADDRESS_SESSION_KEY = "checkout_address_id"


# ---------- helpers ----------

def _cart_items(request):
    cart = get_cart(request, create=False)

    if cart is None:
        return []

    return list(
        cart.items.filter(saved_for_later=False)
        .select_related("variant__product")
        .prefetch_related(
            "variant__product__images",
            "variant__stocks__warehouse"
        )
    )


def _problems(items):
    """Anything in the cart that stops the customer from checking out."""

    problems = []

    for i in items:
        name = i.variant.product.name

        if not i.is_available:
            problems.append(
                f"{name} is no longer available. "
                "Please remove it from your cart."
            )

        elif i.variant.available_stock < i.quantity:
            left = max(i.variant.available_stock, 0)

            problems.append(
                f"Only {left} of {name} left in stock. "
                "Please reduce the quantity."
            )

    return problems


def _start(request):
    """Common checks for every checkout step."""

    items = _cart_items(request)

    if not items:
        messages.error(request, "Your cart is empty.")
        return None, redirect("cart")

    problems = _problems(items)

    if problems:
        for p in problems:
            messages.error(request, p)

        return None, redirect("cart")

    return items, None


def _address_and_pin(request):
    """Get selected address and its serviceable pincode."""

    pk = request.session.get(ADDRESS_SESSION_KEY)

    address = (
        Address.objects.filter(
            pk=pk,
            user=request.user
        ).first()
        if pk else None
    )

    if address is None:
        return None, None

    pin = Pincode.objects.filter(
        code=address.pincode,
        is_serviceable=True
    ).first()

    return address, pin


def _after_order(order):
    """Where to send the customer once an order exists."""

    if (
        order.payment_method == "online"
        and order.status == "PENDING_PAYMENT"
    ):
        return redirect(
            "payment_start",
            order_number=order.order_number
        )

    return redirect(
        "order_success",
        order_number=order.order_number
    )


# ---------- checkout steps ----------

@login_required
def checkout_address(request):

    items, response = _start(request)

    if response:
        return response

    addresses = list(
        Address.objects.filter(user=request.user)
    )

    ok_codes = set(
        Pincode.objects.filter(
            code__in=[a.pincode for a in addresses],
            is_serviceable=True
        ).values_list("code", flat=True)
    )

    for a in addresses:
        a.serviceable = a.pincode in ok_codes

    if request.method == "POST":

        raw = request.POST.get("address_id", "")

        chosen = next(
            (
                a for a in addresses
                if raw.isdigit() and a.pk == int(raw)
            ),
            None
        )

        if chosen is None:
            messages.error(
                request,
                "Please choose a delivery address."
            )

        elif not chosen.serviceable:
            messages.error(
                request,
                "Sorry, we do not deliver to this pincode yet. "
                "Please choose another address."
            )

        else:
            request.session[ADDRESS_SESSION_KEY] = chosen.pk
            return redirect("checkout_review")

    default = next(
        (
            a for a in addresses
            if a.is_default and a.serviceable
        ),
        None
    )

    selected_id = (
        request.session.get(ADDRESS_SESSION_KEY)
        or (default.pk if default else None)
    )

    return render(
        request,
        "checkout/address.html",
        {
            "addresses": addresses,
            "selected_id": selected_id,
        }
    )


@login_required
def checkout_review(request):

    items, response = _start(request)

    if response:
        return response

    address, pin = _address_and_pin(request)

    if address is None:
        return redirect("checkout_address")

    if pin is None:
        messages.error(
            request,
            "Sorry, we do not deliver to this pincode yet. "
            "Please choose another address."
        )
        return redirect("checkout_address")

    return render(
        request,
        "checkout/review.html",
        {
            "items": items,
            "address": address,
            "totals": cart_totals(items),
            "cod_fee": COD_FEE,
        }
    )


@login_required
def checkout_payment(request):

    if request.method == "POST":
        return _submit_payment(request)

    items, response = _start(request)

    if response:
        return response

    address, pin = _address_and_pin(request)

    if address is None:
        return redirect("checkout_address")

    if pin is None:
        messages.error(
            request,
            "Sorry, we do not deliver to this pincode yet. "
            "Please choose another address."
        )
        return redirect("checkout_address")

    totals = cart_totals(items)

    cod_ok = True
    cod_reason = ""

    if not pin.cod_available:

        cod_ok = False
        cod_reason = (
            "Cash on Delivery is not available for your pincode."
        )

    elif totals["total"] > COD_MAX_ORDER_VALUE:

        cod_ok = False
        cod_reason = (
            "Cash on Delivery is available only for orders "
            "up to Rs. 5,000."
        )

    # FIX: Keep outside the if/elif conditions.
    online_ok = gateway.is_configured()

    default_method = (
        "cod" if cod_ok
        else ("online" if online_ok else "")
    )

    return render(
        request,
        "checkout/payment.html",
        {
            "items": items,
            "address": address,
            "totals": totals,
            "cod_fee": COD_FEE,
            "cod_total": totals["total"] + COD_FEE,
            "online_total": totals["total"],
            "cod_ok": cod_ok,
            "cod_reason": cod_reason,
            "online_ok": online_ok,
            "default_method": default_method,
            "idempotency_key": uuid.uuid4(),
        }
    )


def _submit_payment(request):

    try:
        key = uuid.UUID(
            request.POST.get("idempotency_key", "")
        )

    except ValueError:
        messages.error(
            request,
            "Something went wrong. Please try again."
        )
        return redirect("checkout_payment")

    # Double click or page refresh:
    # Check whether this order was already created.

    existing = Order.objects.filter(
        idempotency_key=key,
        user=request.user
    ).first()

    if existing:
        return _after_order(existing)

    items, response = _start(request)

    if response:
        return response

    address, pin = _address_and_pin(request)

    if address is None or pin is None:
        return redirect("checkout_address")

    method = request.POST.get("payment_method")

    if method not in ("cod", "online"):
        messages.error(
            request,
            "Please choose a payment method."
        )
        return redirect("checkout_payment")

    if method == "online" and not gateway.is_configured():
        messages.error(
            request,
            "Online payment is not available right now. "
            "Please choose Cash on Delivery."
        )
        return redirect("checkout_payment")

    try:
        order = place_order(
            request.user,
            get_cart(request, create=False),
            address,
            method,
            key
        )

    except OrderError as e:
        messages.error(request, str(e))
        return redirect("checkout_payment")

    request.session.pop(ADDRESS_SESSION_KEY, None)

    return _after_order(order)


# ---------- after the order ----------

@login_required
def order_success(request, order_number):

    order = get_object_or_404(
        Order.objects.prefetch_related("items"),
        order_number=order_number,
        user=request.user
    )

    return render(
        request,
        "orders/success.html",
        {"order": order}
    )


@login_required
def order_list(request):

    orders = (
        Order.objects.filter(user=request.user)
        .prefetch_related("items")
    )

    return render(
        request,
        "orders/list.html",
        {"orders": orders}
    )


@login_required
def order_detail(request, order_number):

    order = get_object_or_404(
        Order.objects.prefetch_related("items", "history"),
        order_number=order_number,
        user=request.user
    )

    can_pay = bool(
        order.status == "PENDING_PAYMENT"
        and order.payment_method == "online"
        and order.reserved_until
        and order.reserved_until > timezone.now()
    )

    return render(
        request,
        "orders/detail.html",
        {
            "order": order,
            "can_pay": can_pay,
        }
    )
