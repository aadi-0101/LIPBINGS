import uuid

from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.db import models
from mptt.models import MPTTModel, TreeForeignKey
from PIL import Image

from apps.core.models import TimeStampedModel

from .images import to_webp


# ---------- Category and Brand ----------

def upload_path(instance, filename):
    ext = filename.rsplit(".", 1)[-1].lower()
    return f"products/{uuid.uuid4().hex}.{ext}"        # never use the user's filename


def validate_image(f):
    if f.size > 5 * 1024 * 1024:
        raise ValidationError("Image must be smaller than 5 MB.")
    try:
        img = Image.open(f)
        img.verify()                                    # is it a real image?
    except Exception:
        raise ValidationError("This file is not a valid image.")
    f.seek(0)


def category_path(instance, filename):
    return f"categories/{uuid.uuid4().hex}.{filename.rsplit('.', 1)[-1].lower()}"


class Category(MPTTModel):
    name = models.CharField(max_length=100)
    slug = models.SlugField(unique=True)
    parent = TreeForeignKey("self", null=True, blank=True,
                            on_delete=models.CASCADE, related_name="children")
    image = models.ImageField(
        upload_to=category_path, blank=True,
        validators=[FileExtensionValidator(["jpg", "jpeg", "png", "webp"]), validate_image])
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)

    def save(self, *args, **kwargs):
        if self.image and not self.image._committed:      # a new upload
            self.image = to_webp(self.image)
        super().save(*args, **kwargs)

    class MPTTMeta:
        order_insertion_by = ["sort_order", "name"]

    class Meta:
        verbose_name_plural = "categories"

    def __str__(self):
        return self.name


class Brand(models.Model):
    name = models.CharField(max_length=80)
    slug = models.SlugField(unique=True)

    def __str__(self):
        return self.name


# ---------- Product ----------

class Product(TimeStampedModel):
    MATERIALS = [
        ("ceramic", "Ceramic"),
        ("porcelain", "Porcelain"),
        ("stoneware", "Stoneware"),
        ("terracotta", "Terracotta"),
        ("bone_china", "Bone China"),
    ]

    name = models.CharField(max_length=200)
    slug = models.SlugField(unique=True)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="products")
    brand = models.ForeignKey(Brand, null=True, blank=True, on_delete=models.SET_NULL)
    short_description = models.CharField(max_length=300, blank=True)
    description = models.TextField(blank=True)
    material = models.CharField(max_length=12, choices=MATERIALS, default="ceramic")
    care_instructions = models.TextField(blank=True)

    is_microwave_safe = models.BooleanField(default=False)
    is_dishwasher_safe = models.BooleanField(default=False)
    is_handmade = models.BooleanField(default=False)
    is_fragile = models.BooleanField(default=True)

    hsn_code = models.CharField(max_length=8, blank=True)
    gst_rate = models.DecimalField(max_digits=4, decimal_places=2, default=12)

    is_active = models.BooleanField(default=False)      # draft until published
    is_featured = models.BooleanField(default=False)

    avg_rating = models.DecimalField(max_digits=3, decimal_places=2, default=0)
    review_count = models.PositiveIntegerField(default=0)
    total_sold = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-created_at"]

    @property
    def default_variant(self):
        """The variant shown on cards (the default one, else the cheapest)."""
        variants = [v for v in self.variants.all() if v.is_active]
        if not variants:
            return None
        for v in variants:
            if v.is_default:
                return v
        return min(variants, key=lambda v: v.selling_price)

    @property
    def primary_image(self):
        images = list(self.images.all())
        for img in images:
            if img.is_primary:
                return img
        return images[0] if images else None

    @property
    def discount_percent(self):
        v = self.default_variant
        if v and v.mrp > v.selling_price:
            return int((v.mrp - v.selling_price) * 100 / v.mrp)
        return 0

    def __str__(self):
        return self.name


class ProductVariant(TimeStampedModel):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="variants")
    sku = models.CharField(max_length=40, unique=True)
    color = models.CharField(max_length=40, blank=True)
    size = models.CharField(max_length=40, blank=True)
    set_of = models.PositiveSmallIntegerField(default=1)

    weight_g = models.PositiveIntegerField(default=0)
    packed_weight_g = models.PositiveIntegerField(default=0)

    mrp = models.DecimalField(max_digits=10, decimal_places=2)
    selling_price = models.DecimalField(max_digits=10, decimal_places=2)
    cost_price = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    is_default = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(selling_price__lte=models.F("mrp")),
                name="selling_price_lte_mrp",
            ),
        ]

    @property
    def label(self):
        """Short text shown on the variant buttons, e.g. 'Blue / Set of 2'."""
        parts = [self.color, self.size]
        if self.set_of > 1:
            parts.append(f"Set of {self.set_of}")
        return " / ".join(p for p in parts if p) or self.sku

    @property
    def available_stock(self):
        return sum(s.available for s in self.stocks.all() if s.warehouse.is_active)

    def __str__(self):
        return f"{self.product.name} ({self.sku})"


# ---------- Images ----------

class ProductImage(TimeStampedModel):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="images")
    variant = models.ForeignKey(ProductVariant, null=True, blank=True,
                                on_delete=models.SET_NULL)
    image = models.ImageField(
        upload_to=upload_path,
        validators=[FileExtensionValidator(["jpg", "jpeg", "png", "webp"]), validate_image],
    )
    alt_text = models.CharField(max_length=150, blank=True)
    sort_order = models.PositiveIntegerField(default=0)
    is_primary = models.BooleanField(default=False)

    class Meta:
        ordering = ["sort_order"]

    def save(self, *args, **kwargs):
        if self.image and not self.image._committed:      # a new upload
            self.image = to_webp(self.image)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Image for {self.product.name}"