import uuid

from django.conf import settings
from django.db import models

from apps.core.models import TimeStampedModel


class Order(TimeStampedModel):
    STATUSES = [(s, s.replace("_", " ").title()) for s in (
        "PENDING_PAYMENT", "PAYMENT_FAILED", "CONFIRMED", "PACKED", "SHIPPED",
        "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED", "RTO", "ON_HOLD")]
    PAYMENT_METHODS = [("cod", "Cash on Delivery"), ("online", "Online payment")]
    PAYMENT_STATUSES = [("pending", "Pending"), ("paid", "Paid"),
                        ("failed", "Failed"), ("refunded", "Refunded")]

    order_number = models.CharField(max_length=24, unique=True)
    idempotency_key = models.UUIDField(unique=True, default=uuid.uuid4)   # stops double orders
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                             related_name="orders")
    shipping_address = models.JSONField()                # a snapshot, not a link

    subtotal = models.DecimalField(max_digits=10, decimal_places=2)
    shipping_fee = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    cod_fee = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    grand_total = models.DecimalField(max_digits=10, decimal_places=2)

    payment_method = models.CharField(max_length=10, choices=PAYMENT_METHODS)
    payment_status = models.CharField(max_length=10, choices=PAYMENT_STATUSES, default="pending")
    status = models.CharField(max_length=20, choices=STATUSES, default="PENDING_PAYMENT",
                              db_index=True)

    reserved_until = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    notes = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(condition=models.Q(grand_total__gte=0),
                                   name="order_total_gte_0"),
        ]

    def __str__(self):
        return self.order_number


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    variant = models.ForeignKey("catalogue.ProductVariant", on_delete=models.PROTECT)
    warehouse = models.ForeignKey("inventory.Warehouse", on_delete=models.PROTECT)
    # snapshots: a later price or name change must not change an old order
    product_name = models.CharField(max_length=200)
    sku = models.CharField(max_length=40)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    quantity = models.PositiveSmallIntegerField()
    line_total = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self):
        return f"{self.product_name} x {self.quantity}"


class OrderStatusHistory(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="history")
    from_status = models.CharField(max_length=20, blank=True)
    to_status = models.CharField(max_length=20)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                   on_delete=models.SET_NULL)
    note = models.CharField(max_length=200, blank=True)
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["timestamp", "id"]