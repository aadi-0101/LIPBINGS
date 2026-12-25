from django.db import transaction

from apps.catalogue.models import ProductVariant

from .models import Cart, CartItem

MAX_QTY = 10
CART_SESSION_KEY = "cart_id"


class CartError(Exception):
    """A problem we can show to the customer."""


def get_cart(request, create=True):
    """Return the user's cart, or the guest cart stored in the session."""
    if request.user.is_authenticated:
        if create:
            cart, _ = Cart.objects.get_or_create(user=request.user)
            return cart
        return Cart.objects.filter(user=request.user).first()

    cart_id = request.session.get(CART_SESSION_KEY)
    cart = Cart.objects.filter(pk=cart_id, user__isnull=True).first() if cart_id else None
    if cart is None and create:
        cart = Cart.objects.create()
        request.session[CART_SESSION_KEY] = cart.pk
    return cart


def parse_quantity(value, minimum=1):
    try:
        qty = int(value)
    except (TypeError, ValueError):
        raise CartError("Please enter a valid quantity.")
    if not minimum <= qty <= MAX_QTY:
        raise CartError(f"Quantity must be between {minimum} and {MAX_QTY}.")
    return qty


def add_item(cart, variant_id, quantity):
    qty = parse_quantity(quantity)
    if not str(variant_id).isdigit():
        raise CartError("This product is not available.")

    variant = (ProductVariant.objects
               .filter(pk=variant_id, is_active=True, product__is_active=True)
               .first())
    if variant is None:
        raise CartError("This product is not available.")

    item, created = CartItem.objects.get_or_create(
        cart=cart, variant=variant, defaults={"quantity": qty})
    if not created:
        item.quantity = min(item.quantity + qty, MAX_QTY)
        item.saved_for_later = False
        item.save()
    return item


def set_quantity(item, quantity):
    item.quantity = parse_quantity(quantity)
    item.save(update_fields=["quantity", "updated_at"])


@transaction.atomic
def merge_guest_cart(guest_cart_id, user):
    """Move the items of a guest cart into the user's own cart."""
    guest = Cart.objects.filter(pk=guest_cart_id, user__isnull=True).first()
    if guest is None:
        return
    mine, _ = Cart.objects.get_or_create(user=user)
    for gi in guest.items.all():
        item, created = CartItem.objects.get_or_create(
            cart=mine, variant=gi.variant,
            defaults={"quantity": gi.quantity, "saved_for_later": gi.saved_for_later})
        if not created:
            item.quantity = min(item.quantity + gi.quantity, MAX_QTY)
            item.save()
    guest.delete()