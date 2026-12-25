from decimal import Decimal, InvalidOperation

from django.db.models import Min, Q
from django.shortcuts import get_object_or_404
from django.views.generic import DetailView, ListView

from .models import Category, Product

SORT_OPTIONS = {
    "new": ("Newest", "-created_at"),
    "price_low": ("Price: Low to High", "min_price"),
    "price_high": ("Price: High to Low", "-min_price"),
    "popular": ("Popularity", "-total_sold"),
    "rating": ("Rating", "-avg_rating"),
}


def to_decimal(value):
    """Safely convert a query-string value to Decimal, or return None."""
    try:
        d = Decimal(value)
    except (InvalidOperation, TypeError):
        return None
    return d if d.is_finite() and d >= 0 else None


class CategoryListView(ListView):
    template_name = "catalogue/category_list.html"
    context_object_name = "products"
    paginate_by = 12

    def get_queryset(self):
        self.category = get_object_or_404(Category, slug=self.kwargs["slug"], is_active=True)
        categories = self.category.get_descendants(include_self=True)   # include subcategories

        qs = (Product.objects
              .filter(is_active=True, category__in=categories)
              .annotate(min_price=Min("variants__selling_price",
                                      filter=Q(variants__is_active=True)))
              .filter(min_price__isnull=False)          # hide products with no active variant
              .prefetch_related("variants", "images"))

        g = self.request.GET

        min_price = to_decimal(g.get("min_price"))
        max_price = to_decimal(g.get("max_price"))
        if min_price is not None:
            qs = qs.filter(min_price__gte=min_price)
        if max_price is not None:
            qs = qs.filter(min_price__lte=max_price)

        if g.get("material") in dict(Product.MATERIALS):
            qs = qs.filter(material=g["material"])
        if g.get("microwave") == "1":
            qs = qs.filter(is_microwave_safe=True)
        if g.get("dishwasher") == "1":
            qs = qs.filter(is_dishwasher_safe=True)
        if g.get("handmade") == "1":
            qs = qs.filter(is_handmade=True)

        sort = g.get("sort", "new")
        order_by = SORT_OPTIONS.get(sort, SORT_OPTIONS["new"])[1]
        return qs.order_by(order_by, "-id")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        params = self.request.GET.copy()
        params.pop("page", None)                         # keep filters when changing page
        ctx.update({
            "category": self.category,
            "subcategories": self.category.get_children().filter(is_active=True),
            "materials": Product.MATERIALS,
            "sort_options": [(k, v[0]) for k, v in SORT_OPTIONS.items()],
            "querystring": params.urlencode(),
        })
        return ctx
class ProductDetailView(DetailView):
    template_name = "catalogue/product_detail.html"
    context_object_name = "product"

    def get_queryset(self):
        return (Product.objects
                .filter(is_active=True)
                .select_related("category", "brand")
                                .prefetch_related("variants__stocks__warehouse", "images"))

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        product = self.object
        variants = [v for v in product.variants.all() if v.is_active]

        # Which variant is selected? (?variant=<id>), else the default one
        selected = None
        vid = self.request.GET.get("variant")
        if vid and vid.isdigit():
            selected = next((v for v in variants if v.id == int(vid)), None)
        if selected is None:
            selected = product.default_variant

        # Images linked to the selected variant come first
        images = list(product.images.all())
        if selected:
            images.sort(key=lambda i: 0 if i.variant_id == selected.id else 1)

        discount = 0
        if selected and selected.mrp > selected.selling_price:
            discount = int((selected.mrp - selected.selling_price) * 100 / selected.mrp)
        stock = selected.available_stock if selected else 0

        related = (Product.objects
                   .filter(is_active=True, category=product.category)
                   .exclude(pk=product.pk)
                   .prefetch_related("variants", "images")[:4])

        ctx.update({
            "variants": variants,
            "selected": selected,
            "images": images,
            "discount": discount,
            "related_products": related,
            "stock": stock,
            "max_qty": min(stock, 10),
        })
        return ctx