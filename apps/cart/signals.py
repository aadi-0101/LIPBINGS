from django.contrib.auth.signals import user_logged_in
from django.dispatch import receiver

from .services import CART_SESSION_KEY, merge_guest_cart


@receiver(user_logged_in)
def merge_cart_on_login(sender, request, user, **kwargs):
    if request is None:
        return
    guest_id = request.session.pop(CART_SESSION_KEY, None)
    if guest_id:
        merge_guest_cart(guest_id, user)