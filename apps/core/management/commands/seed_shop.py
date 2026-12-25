from django.conf import settings
from django.core.files import File
from django.core.management.base import BaseCommand

from apps.catalogue.models import Category, Product, ProductImage, ProductVariant
from apps.inventory.models import Stock, Warehouse

CATEGORIES = ["dinner-sets", "mugs-cups", "bowls", "vases", "planters", "serveware", "home-decor", "others"]
# name/image, category, price, mrp
PRODUCTS = [
    ("royal-bloom-dinner-set", "dinner-sets", 1899, 2499),
    ("floral-dinner-set", "dinner-sets", 1599, 1999),
    ("elegant-mug-set", "mugs-cups", 699, 899),
    ("striped-ceramic-bowls", "bowls", 799, 999),
    ("modern-vase", "vases", 649, 849),
    ("ceramic-vase", "vases", 749, 749),
    ("face-planter-pot", "planters", 599, 799),
    ("blue-serveware", "serveware", 1199, 1499),
    ("ceramic-bottle", "others", 499, 649),
]


class Command(BaseCommand):
    help = "Load starter categories and products. Safe to run again."

    def add_arguments(self, parser):
        parser.add_argument("--categories-only", action="store_true")

    def handle(self, *args, **options):
        images = settings.BASE_DIR / "static" / "img"
        warehouse = Warehouse.objects.first() or Warehouse.objects.create(name="Main", pincode="201001")
        categories = {}
        for order, slug in enumerate(CATEGORIES):
            category, _ = Category.objects.get_or_create(
                slug=slug, defaults={"name": slug.replace("-", " ").title(), "sort_order": order})
            if not category.image:
                with open(images / f"{slug}.webp", "rb") as f:
                    category.image.save(f"{slug}.webp", File(f))
            categories[slug] = category
        products = [] if options["categories_only"] else PRODUCTS
        for slug, category, price, mrp in products:
            product, created = Product.objects.get_or_create(slug=slug, defaults={
                "name": slug.replace("-", " ").title(), "category": categories[category],
                "is_active": True, "is_featured": True})
            if not created:
                continue
            variant = ProductVariant.objects.create(
                product=product, sku=f"LB-{slug}"[:40], selling_price=price, mrp=mrp, is_default=True)
            Stock.objects.create(variant=variant, warehouse=warehouse, quantity_on_hand=20)
            with open(images / f"{slug}.webp", "rb") as f:
                ProductImage(product=product, is_primary=True, alt_text=product.name).image.save(
                    f"{slug}.webp", File(f))
        self.stdout.write("Shop data ready.")
