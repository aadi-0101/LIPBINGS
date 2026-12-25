from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User, CustomerProfile


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    ordering = ("email",)
    list_display = ("email", "phone", "role", "is_active")
    list_filter = ("role", "is_active", "is_staff")
    search_fields = ("email", "phone")

    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Personal", {"fields": ("first_name", "last_name", "phone")}),
        ("Role", {"fields": ("role", "is_phone_verified", "is_email_verified")}),
        ("Permissions", {"fields": ("is_active", "is_staff", "is_superuser",
                                    "groups", "user_permissions")}),
    )
    add_fieldsets = (
        (None, {"classes": ("wide",),
                "fields": ("email", "phone", "password1", "password2")}),
    )


admin.site.register(CustomerProfile)
