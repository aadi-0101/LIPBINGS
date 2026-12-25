from django.contrib import messages
from django.contrib.auth.decorators import user_passes_test
from django.core.exceptions import ValidationError
from django.db.models import Count, F, Q, Sum
from django.utils.http import url_has_allowed_host_and_scheme
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from django.utils import timezone

from apps.inventory.models import Stock, StockMovement
from apps.catalogue.models import Category, Product, ProductImage, ProductVariant
from apps.orders.models import Order

from .health import shop_health
from .forms import DetailsForm, ProductForm, VariantForm
from .services import NEXT_STEP, add_photo, advance, create_product, update_variant

owner_only = user_passes_test(lambda u: u.is_active and u.is_superuser)


@owner_only
def home(request):
    request.session.pop("view_shop", None)
    form = ProductForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        try:
            create_product(form.cleaned_data, request.user)
        except ValidationError as error:
            form.add_error("photo", error.messages)
        else:
            messages.success(request, "Product added to the shop.")
            return redirect("dashboard")
    orders = list(Order.objects.filter(status__in=NEXT_STEP).order_by("created_at"))
    for order in orders:
        order.next_step = NEXT_STEP[order.status]
    sold = Order.objects.exclude(status__in=["PENDING_PAYMENT", "PAYMENT_FAILED", "CANCELLED"])
    return render(request, "dashboard/home.html", {
        "health": shop_health(), "form": form, "orders": orders,
        "today": sold.filter(created_at__date=timezone.localdate()).aggregate(
            sales=Sum("grand_total"), orders=Count("id")),
        "to_pack": Order.objects.filter(status="CONFIRMED").count(),
        "low_stock": Stock.objects.filter(
            quantity_on_hand__lte=F("quantity_reserved") + F("reorder_level")).select_related("variant__product"),
    })


@owner_only
@require_POST
def edit_variant(request, pk):
    variant = get_object_or_404(ProductVariant, pk=pk)
    form = VariantForm(request.POST)
    if form.is_valid():
        try:
            update_variant(variant, form.cleaned_data, request.user)
        except ValueError as error:
            messages.error(request, str(error))
        else:
            messages.success(request, f"{variant.product.name} saved.")
    else:
        messages.error(request, " ".join(e for errors in form.errors.values() for e in errors))
    return back(request)


def back(request):
    """Return to the screen the form was sent from (only on this site)."""
    url = request.POST.get("next", "")
    if url_has_allowed_host_and_scheme(url, {request.get_host()}, request.is_secure()):
        return redirect(url)
    return redirect("dashboard")


def with_stock(variants):
    for variant in variants:
        stocks = sorted(variant.stocks.all(), key=lambda s: s.pk)[:1]   # the row set_stock edits
        variant.on_hand = sum(s.quantity_on_hand for s in stocks)
        variant.held = sum(s.quantity_reserved for s in stocks)
        variant.available = variant.on_hand - variant.held
        level = stocks[0].reorder_level if stocks else 5
        variant.state = "out" if variant.available <= 0 else "low" if variant.available <= level else "ok"
    return variants


@owner_only
def inventory(request):
    query = request.GET.get("q", "").strip()[:100]
    category = request.GET.get("category", "")
    tab = request.GET.get("tab", "all")
    found = (ProductVariant.objects.select_related("product", "product__category")
             .prefetch_related("stocks", "product__images").order_by("-created_at"))
    if query:
        found = found.filter(Q(product__name__icontains=query) | Q(sku__icontains=query))
    if category.isdigit():
        found = found.filter(product__category_id=category)
    rows = with_stock(list(found))
    tests = {
        "all": ("All", lambda v: True),
        "live": ("Live", lambda v: v.product.is_active),
        "hidden": ("Hidden", lambda v: not v.product.is_active),
        "low": ("Low stock", lambda v: v.state == "low"),
        "out": ("Out of stock", lambda v: v.state == "out"),
    }
    tab = tab if tab in tests else "all"
    tabs = [(key, label, sum(map(test, rows))) for key, (label, test) in tests.items()]
    return render(request, "dashboard/inventory.html", {
        "rows": [v for v in rows if tests[tab][1](v)], "tabs": tabs, "tab": tab,
        "query": query, "category": category, "categories": Category.objects.all()})


@owner_only
def edit_product(request, pk):
    product = get_object_or_404(Product, pk=pk)
    form = DetailsForm(request.POST or None, instance=product)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Product details saved.")
        return redirect("edit_product", pk=pk)
    return render(request, "dashboard/product.html", {
        "product": product, "form": form, "images": product.images.all(),
        "variants": with_stock(list(product.variants.prefetch_related("stocks"))),
        "history": StockMovement.objects.filter(variant__product=product).select_related("variant")[:10]})


@owner_only
@require_POST
def upload_photos(request, pk):
    product = get_object_or_404(Product, pk=pk)
    for file in request.FILES.getlist("photos"):
        try:
            add_photo(product, file)
        except ValidationError as error:
            messages.error(request, f"{file.name}: {' '.join(error.messages)}")
        else:
            messages.success(request, f"{file.name} added.")
    return redirect("edit_product", pk=pk)


@owner_only
@require_POST
def change_photo(request, pk):
    image = get_object_or_404(ProductImage, pk=pk)
    others = ProductImage.objects.filter(product=image.product_id).exclude(pk=pk)
    if request.POST.get("action") == "delete":
        was_main = image.is_primary
        image.delete()
        first = others.first()
        if was_main and first:
            others.filter(pk=first.pk).update(is_primary=True)
        messages.success(request, "Photo removed.")
    else:
        others.update(is_primary=False)
        ProductImage.objects.filter(pk=pk).update(is_primary=True)
        messages.success(request, "Main photo changed.")
    return redirect("edit_product", pk=image.product_id)


@owner_only
@require_POST
def toggle_live(request, pk):
    product = get_object_or_404(Product, pk=pk)
    Product.objects.filter(pk=pk).update(is_active=not product.is_active)
    messages.success(request, f"{product.name} is now {'hidden' if product.is_active else 'live'}.")
    return back(request)


@owner_only
@require_POST
def advance_order(request, pk):
    order = get_object_or_404(Order, pk=pk)
    # The form sends the status the owner saw, so a double click cannot skip a step.
    if request.POST.get("seen") == order.status:
        advance(order, request.user)
    return redirect("dashboard")