from django.contrib import messages
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .models import CartItem
from .pricing import cart_totals
from .services import MAX_QTY, CartError, add_item, get_cart, set_quantity


def _safe_next(request):
    """Return the 'next' URL only if it points to our own site."""
    nxt = request.POST.get("next", "")
    if nxt and url_has_allowed_host_and_scheme(
            nxt, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return nxt
    return reverse("cart")


def _own_item(request, pk):
    """Only items from the visitor's own cart can be touched."""
    cart = get_cart(request, create=False)
    if cart is None:
        raise Http404
    return get_object_or_404(
        CartItem.objects.select_related("variant__product"), pk=pk, cart=cart)


def cart_detail(request):
    cart = get_cart(request, create=False)
    items = []
    if cart:
        items = list(cart.items
                     .select_related("variant__product")
                     .prefetch_related("variant__product__images", "variant__stocks__warehouse"))

    active = [i for i in items if not i.saved_for_later and i.is_available]
    unavailable = [i for i in items if not i.saved_for_later and not i.is_available]
    saved = [i for i in items if i.saved_for_later]

    return render(request, "cart/cart.html", {
        "active_items": active,
        "unavailable_items": unavailable,
        "saved_items": saved,
        "totals": cart_totals(active),
        "max_qty": MAX_QTY,
    })


@require_POST
def cart_add(request):
    cart = get_cart(request)
    try:
        add_item(cart, request.POST.get("variant_id"), request.POST.get("quantity", 1))
    except CartError as e:
        messages.error(request, str(e))
        return redirect(_safe_next(request))
    messages.success(request, "Added to your cart.")
    return redirect("cart")


@require_POST
def cart_update(request, pk):
    item = _own_item(request, pk)
    try:
        set_quantity(item, request.POST.get("quantity"))
    except CartError as e:
        messages.error(request, str(e))
    return redirect("cart")


@require_POST
def cart_remove(request, pk):
    _own_item(request, pk).delete()
    messages.success(request, "Item removed.")
    return redirect("cart")


@require_POST
def cart_save(request, pk):
    item = _own_item(request, pk)
    item.saved_for_later = not item.saved_for_later
    item.save(update_fields=["saved_for_later", "updated_at"])
    return redirect("cart")