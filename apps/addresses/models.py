from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models, transaction

from apps.core.models import TimeStampedModel

pincode_validator = RegexValidator(r"^\d{6}$", "Enter a valid 6-digit pincode.")
phone_validator = RegexValidator(r"^[6-9]\d{9}$", "Enter a valid 10-digit mobile number.")


class Pincode(TimeStampedModel):
    code = models.CharField(max_length=6, unique=True, validators=[pincode_validator])
    city = models.CharField(max_length=80)
    state = models.CharField(max_length=60)
    is_serviceable = models.BooleanField(default=True)
    cod_available = models.BooleanField(default=True)
    estimated_days = models.PositiveSmallIntegerField(default=5)

    def __str__(self):
        return f"{self.code} - {self.city}"


class Address(TimeStampedModel):
    TYPES = [("home", "Home"), ("work", "Work"), ("other", "Other")]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                             related_name="addresses")
    full_name = models.CharField(max_length=120)
    phone = models.CharField(max_length=10, validators=[phone_validator])
    line1 = models.CharField("House / Flat / Building", max_length=200)
    line2 = models.CharField("Street / Area", max_length=200, blank=True)
    landmark = models.CharField(max_length=120, blank=True)
    city = models.CharField(max_length=80)
    state = models.CharField(max_length=60)
    pincode = models.CharField(max_length=6, validators=[pincode_validator])
    address_type = models.CharField(max_length=5, choices=TYPES, default="home")
    is_default = models.BooleanField(default=False)

    class Meta:
        ordering = ["-is_default", "-created_at"]
        verbose_name_plural = "addresses"

    def __str__(self):
        return f"{self.full_name}, {self.city} {self.pincode}"

    def save(self, *args, **kwargs):
        with transaction.atomic():
            # the first address of a user is always the default
            if not Address.objects.filter(user=self.user).exclude(pk=self.pk).exists():
                self.is_default = True
            super().save(*args, **kwargs)
            # only one default address per user
            if self.is_default:
                Address.objects.filter(user=self.user).exclude(pk=self.pk).update(is_default=False)