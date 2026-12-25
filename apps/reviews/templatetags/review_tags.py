from django import template

from ..forms import ReviewForm
from ..services import can_review

register = template.Library()


@register.inclusion_tag("reviews/_section.html", takes_context=True)
def product_reviews(context, product):
    return {
        "product": product,
        "reviews": product.reviews.filter(is_approved=True)[:20],
        "form": ReviewForm() if can_review(context["request"].user, product) else None,
        "csrf_token": context.get("csrf_token"),
    }
