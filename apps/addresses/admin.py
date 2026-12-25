from django.contrib import admin

from .models import Address, Pincode


@admin.register(Pincode)
class PincodeAdmin(admin.ModelAdmin):
    list_display = ("code", "city", "state", "is_serviceable", "cod_available", "estimated_days")
    list_filter = ("is_serviceable", "cod_available", "state")
    list_editable = ("is_serviceable", "cod_available", "estimated_days")
    search_fields = ("code", "city")


@admin.register(Address)
class AddressAdmin(admin.ModelAdmin):
    list_display = ("full_name", "user", "city", "pincode", "is_default")
    search_fields = ("full_name", "pincode", "user__email")