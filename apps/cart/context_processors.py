from django.db.models import Sum

from .services import get_cart


def cart_count(request):
    cart = get_cart(request, create=False)       # do not create a cart just for browsing
    count = 0
    if cart:
        count = cart.items.filter(saved_for_later=False).aggregate(n=Sum("quantity"))["n"] or 0
    return {"cart_count": count}