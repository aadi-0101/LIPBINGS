from itertools import product
import uuid

from django.db import transaction
from django.utils.text import slugify

from apps.catalogue.models import Product, ProductImage, ProductVariant
from apps.inventory.models import Stock, StockMovement, Warehouse
from apps.inventory.services import ship
from apps.orders.status import change_status

# The only moves offered to the owner. Cancel and refund stay in /admin/.
NEXT_STEP = {"CONFIRMED": "PACKED", "PACKED": "SHIPPED", "SHIPPED": "DELIVERED"}


def set_stock(variant, quantity, user):
    stock = Stock.objects.select_for_update().filter(variant=variant).order_by("id").first()
    if stock is None:
        warehouse = Warehouse.objects.filter(is_active=True).first() or Warehouse.objects.create(
            name="Main", pincode="201001")
        stock = Stock.objects.create(variant=variant, warehouse=warehouse)
    if quantity < stock.quantity_reserved:
        raise ValueError(f"{stock.quantity_reserved} pieces are held for orders. Enter at least that.")
    change = quantity - stock.quantity_on_hand
    if change:
        stock.quantity_on_hand = quantity
        stock.save()
        StockMovement.objects.create(variant=variant, warehouse=stock.warehouse, change=change,
                                     reason="adjustment", created_by=user, note="Owner panel")


@transaction.atomic
def update_variant(variant, data, user):
    variant.mrp, variant.selling_price = data["mrp"], data["price"]
    variant.save()
    set_stock(variant, data["stock"], user)


@transaction.atomic
def create_product(data, user):
    code = uuid.uuid4().hex[:6]
    product = Product.objects.create(
        name=data["name"], slug=f"{slugify(data['name'])[:40] or 'item'}-{code}",
        category=data["category"], description=data["description"], is_active=True, is_featured=True)
    variant = ProductVariant.objects.create(
        product=product, sku=f"LB-{code}", mrp=data["mrp"], selling_price=data["price"], is_default=True)
    image = ProductImage(product=product, image=data["photo"], alt_text=data["name"][:150], is_primary=True)
    image.full_clean()
    image.save()
    set_stock(variant, data["stock"], user)
    return product
         

def add_photo(product, file):
    image = ProductImage(product=product, image=file, alt_text=product.name[:150],
                         is_primary=not product.images.filter(is_primary=True).exists(),
                         sort_order=product.images.count())
    image.full_clean()
    image.save()
@transaction.atomic
def advance(order, user):
    step = NEXT_STEP.get(order.status)
    if step and change_status(order, step, by=user, note="Owner panel") and step == "SHIPPED":
        for item in order.items.all():
            ship(item.variant_id, item.warehouse_id, item.quantity, order.order_number, user)
