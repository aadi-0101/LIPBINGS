from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from apps.core.models import TimeStampedModel


class Warehouse(TimeStampedModel):
    name = models.CharField(max_length=80)
    pincode = models.CharField(max_length=6)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.name


class Stock(TimeStampedModel):
    variant = models.ForeignKey("catalogue.ProductVariant", on_delete=models.CASCADE,
                                related_name="stocks")
    warehouse = models.ForeignKey(Warehouse, on_delete=models.CASCADE, related_name="stocks")
    quantity_on_hand = models.IntegerField(default=0)
    quantity_reserved = models.IntegerField(default=0)
    reorder_level = models.PositiveIntegerField(default=5)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["variant", "warehouse"],
                                    name="unique_stock_per_warehouse"),
            models.CheckConstraint(condition=models.Q(quantity_on_hand__gte=0),
                                   name="stock_on_hand_gte_0"),
            models.CheckConstraint(condition=models.Q(quantity_reserved__gte=0),
                                   name="stock_reserved_gte_0"),
            models.CheckConstraint(
                condition=models.Q(quantity_reserved__lte=models.F("quantity_on_hand")),
                name="stock_reserved_lte_on_hand"),
        ]

    @property
    def available(self):
        return self.quantity_on_hand - self.quantity_reserved

    def clean(self):
        if self.quantity_on_hand < self.quantity_reserved:
            raise ValidationError(
                "Quantity on hand cannot be lower than the quantity already reserved.")

    def __str__(self):
        return f"{self.variant.sku} @ {self.warehouse.name}"


class StockMovement(TimeStampedModel):
    """Ledger: every change in stock is written here and never edited."""
    REASONS = [
        ("opening", "Opening stock"),
        ("purchase", "Purchase"),
        ("sale", "Sale"),
        ("return", "Return"),
        ("damage", "Damage"),
        ("adjustment", "Adjustment"),
        ("cancel", "Cancel"),
    ]
    variant = models.ForeignKey("catalogue.ProductVariant", on_delete=models.PROTECT)
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT)
    change = models.IntegerField()                       # + or -
    reason = models.CharField(max_length=12, choices=REASONS)
    reference = models.CharField(max_length=40, blank=True)   # e.g. an order number
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                   on_delete=models.SET_NULL)
    note = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["-created_at"]