from django.contrib import admin

from .models import Stock, StockMovement, Warehouse


@admin.register(Warehouse)
class WarehouseAdmin(admin.ModelAdmin):
    list_display = ("name", "pincode", "is_active")


@admin.register(Stock)
class StockAdmin(admin.ModelAdmin):
    list_display = ("variant", "warehouse", "quantity_on_hand", "quantity_reserved", "reorder_level")
    search_fields = ("variant__sku", "variant__product__name")
    readonly_fields = ("quantity_reserved",)        # only orders change this

    def save_model(self, request, obj, form, change):
        old = Stock.objects.get(pk=obj.pk).quantity_on_hand if change else 0
        super().save_model(request, obj, form, change)
        delta = obj.quantity_on_hand - old
        if delta:                                    # every manual edit goes in the ledger
            StockMovement.objects.create(
                variant=obj.variant, warehouse=obj.warehouse, change=delta,
                reason="adjustment" if change else "opening",
                created_by=request.user, note="Edited in admin")


@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):
    list_display = ("created_at", "variant", "warehouse", "change", "reason", "reference")
    list_filter = ("reason", "warehouse")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False