from decimal import Decimal

import razorpay
import requests
from django.conf import settings


def is_configured():
    key_id = settings.RAZORPAY_KEY_ID
    secret = settings.RAZORPAY_KEY_SECRET
    return bool(key_id.startswith("rzp_") and secret and secret != "xxx")


def public_key():
    return settings.RAZORPAY_KEY_ID          # only the key id ever goes to the browser


class TimeoutSession(requests.Session):
    """A slow payment API must not hold a server worker forever."""

    def request(self, *args, **kwargs):
        kwargs.setdefault("timeout", 10)
        return super().request(*args, **kwargs)


def get_client():
    return razorpay.Client(session=TimeoutSession(), auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))


def to_paise(amount):
    """Rs. 879.00 -> 87900 (Razorpay wants the smallest currency unit as an integer)."""
    return int((Decimal(amount) * 100).quantize(Decimal("1")))