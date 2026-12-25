from datetime import timedelta

from django.db.models import Count, F, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from apps.catalogue.models import ProductVariant
from apps.inventory.models import Stock
from apps.orders.models import Order, OrderItem

NOT_SOLD = ["PENDING_PAYMENT", "PAYMENT_FAILED", "CANCELLED", "RTO"]


def shop_health(days=30):
    today = timezone.localdate()
    start = today - timedelta(days=days - 1)
    orders = Order.objects.filter(created_at__date__gte=start)
    sold = orders.exclude(status__in=NOT_SOLD)
    total = sold.aggregate(sales=Sum("grand_total"), orders=Count("id"))
    sales, count = total["sales"] or 0, total["orders"]

    previous = (Order.objects.exclude(status__in=NOT_SOLD)
                .filter(created_at__date__gte=start - timedelta(days=days), created_at__date__lt=start)
                .aggregate(sales=Sum("grand_total"))["sales"] or 0)

    daily = dict(sold.annotate(day=TruncDate("created_at")).values_list("day")
                 .annotate(total=Sum("grand_total")).order_by())
    peak = max(daily.values(), default=0)
    trend = []
    for offset in range(days):
        day = start + timedelta(days=offset)
        value = daily.get(day, 0)
        trend.append({"day": day, "value": value, "height": int(value * 100 / peak) if peak else 0})

    items = OrderItem.objects.filter(order__in=sold)
    top = items.values("product_name").annotate(pieces=Sum("quantity"), earned=Sum("line_total")).order_by("-pieces")[:5]

    live = ProductVariant.objects.filter(is_active=True, product__is_active=True)
    in_stock = Stock.objects.filter(quantity_on_hand__gt=F("quantity_reserved")).values("variant_id")
    out_of_stock = live.exclude(pk__in=in_stock).count()
    unsold = live.exclude(pk__in=items.values("variant_id")).count()
    no_photo = live.filter(product__images__isnull=True).count()
    lost = orders.filter(status__in=["CANCELLED", "RTO", "PAYMENT_FAILED"]).count()
    placed = orders.count()
    lost_percent = round(lost * 100 / placed) if placed else 0
    to_pack = Order.objects.filter(status="CONFIRMED").count()

    tips = []
    if out_of_stock:
        tips.append(f"{out_of_stock} live items are out of stock. Restock them or take them off the shop.")
    if to_pack:
        tips.append(f"{to_pack} orders are waiting to be packed.")
    if lost_percent >= 20:
        tips.append(f"{lost_percent}% of orders failed or were cancelled or returned. Check payments and delivery.")
    if no_photo:
        tips.append(f"{no_photo} live items have no photo.")
    if count and unsold:
        tips.append(f"{unsold} items did not sell in {days} days. Try a discount or a better photo.")
    if not count:
        tips.append(f"No sales in {days} days. Share the shop link and check that prices and stock are correct.")

    return {
        "days": days, "sales": sales, "orders": count,
        "average": round(sales / count) if count else 0,
        "change": round((sales - previous) * 100 / previous) if previous else None,
        "lost_percent": lost_percent, "out_of_stock": out_of_stock,
        "trend": trend, "top": top, "tips": tips,
    }
