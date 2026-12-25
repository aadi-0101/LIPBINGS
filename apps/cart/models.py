from django.conf import settings
from django.db import models

from apps.core.models import TimeStampedModel


class Cart(TimeStampedModel):
    # user is empty for a guest cart
    user = models.OneToOneField(settings.AUTH_USER_MODEL, null=True, blank=True,
                                on_delete=models.CASCADE, related_name="cart")

    def __str__(self):
        return f"Cart #{self.pk} ({self.user or 'guest'})"


class CartItem(TimeStampedModel):
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name="items")
    variant = models.ForeignKey("catalogue.ProductVariant", on_delete=models.CASCADE)
    quantity = models.PositiveSmallIntegerField(default=1)
    saved_for_later = models.BooleanField(default=False)

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(fields=["cart", "variant"], name="unique_variant_per_cart"),
            models.CheckConstraint(condition=models.Q(quantity__gte=1), name="cart_qty_gte_1"),
        ]

    @property
    def is_available(self):
        return self.variant.is_active and self.variant.product.is_active

    @property
    def line_total(self):
        return self.variant.selling_price * self.quantity