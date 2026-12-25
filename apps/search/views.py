from django.core.paginator import Paginator
from django.db.models import Min, Q
from django.shortcuts import render

from apps.catalogue.models import Category, Product

# Words people use for the same thing
SYNONYMS = {
    "cup": ["mug"],
    "mug": ["cup"],
    "gamla": ["planter"],
    "pot": ["planter"],
    "planter": ["pot"],
    "crockery": ["dinner"],
}


def term_query(term):
    """Match one search word (or its synonyms) in name, description, category or brand."""
    q = Q()
    for t in [term] + SYNONYMS.get(term, []):
        q |= (Q(name__icontains=t)
              | Q(short_description__icontains=t)
              | Q(category__name__icontains=t)
              | Q(brand__name__icontains=t))
    return q


def search(request):
    query = request.GET.get("q", "").strip()[:100]       # limit the length
    products = Product.objects.none()

    if query:
        qs = (Product.objects
              .filter(is_active=True)
              .annotate(min_price=Min("variants__selling_price",
                                      filter=Q(variants__is_active=True)))
              .filter(min_price__isnull=False)            # hide products with no active variant
              .select_related("category")
              .prefetch_related("variants", "images"))

        for term in query.lower().split()[:5]:            # every word must match
            qs = qs.filter(term_query(term))

        products = qs.order_by("-total_sold", "-created_at")

    page_obj = Paginator(products, 12).get_page(request.GET.get("page"))

    return render(request, "search/results.html", {
        "query": query,
        "page_obj": page_obj,
        "products": page_obj.object_list,
        "total": page_obj.paginator.count,
        "categories": Category.objects.filter(is_active=True, parent__isnull=True),
    })