from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_POST

from apps.catalogue.models import Product

from .forms import ReviewForm
from .services import can_review


@login_required
@require_POST
def add_review(request, slug):
    product = get_object_or_404(Product, slug=slug, is_active=True)
    form = ReviewForm(request.POST)
    if can_review(request.user, product) and form.is_valid():
        form.instance.user, form.instance.product = request.user, product
        form.save()
        messages.success(request, "Review sent. It will appear after approval.")
    else:
        messages.error(request, "Review not saved. Only buyers with a delivered order can review once.")
    return redirect("product", slug=slug)
