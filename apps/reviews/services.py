from apps.orders.models import OrderItem

from .models import Review


def can_review(user, product):
    if not user.is_authenticated or Review.objects.filter(user=user, product=product).exists():
        return False
    return OrderItem.objects.filter(
        order__user=user, order__status="DELIVERED", variant__product=product).exists()
