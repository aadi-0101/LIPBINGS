from django.db import models

from apps.core.models import TimeStampedModel


class Payment(TimeStampedModel):
    STATUSES = [("created", "Created"), ("success", "Success"), ("failed", "Failed")]

    order = models.ForeignKey("orders.Order", on_delete=models.PROTECT, related_name="payments")
    gateway = models.CharField(max_length=12, default="razorpay")
    gateway_order_id = models.CharField(max_length=60, unique=True)
    gateway_payment_id = models.CharField(max_length=60, blank=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=3, default="INR")
    status = models.CharField(max_length=10, choices=STATUSES, default="created")
    paid_at = models.DateTimeField(null=True, blank=True)
    note = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            # one gateway payment can never be attached to two rows
            models.UniqueConstraint(fields=["gateway_payment_id"],
                                    condition=~models.Q(gateway_payment_id=""),
                                    name="unique_gateway_payment_id"),
        ]

    def __str__(self):
        return f"{self.gateway_order_id} ({self.status})"

class WebhookEvent(TimeStampedModel):
    """Every webhook we receive. The event id is unique, so a repeated event is ignored."""
    event_id = models.CharField(max_length=100, unique=True)
    event_type = models.CharField(max_length=60, blank=True)
    payload = models.JSONField()
    processed = models.BooleanField(default=False)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.event_type} {self.event_id}"