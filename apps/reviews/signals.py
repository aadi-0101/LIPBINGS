from django.db.models import Avg, Count
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from apps.catalogue.models import Product

from .models import Review


@receiver([post_save, post_delete], sender=Review)
def update_product_rating(sender, instance, **kwargs):
    """Keep the product's stars in step with its approved reviews."""
    data = Review.objects.filter(product_id=instance.product_id, is_approved=True).aggregate(
        avg=Avg("rating"), total=Count("id"))
    Product.objects.filter(pk=instance.product_id).update(
        avg_rating=round(data["avg"] or 0, 2), review_count=data["total"])