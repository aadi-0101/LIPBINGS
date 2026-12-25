from django.db import IntegrityError, transaction
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.db import connection
from django.urls import reverse

from .models import Category, Product, ProductVariant


def make_product(category, name, slug, mrp=1000, price=800, active=True,
                 featured=False, material="ceramic", sku=None):
    product = Product.objects.create(
        name=name, slug=slug, category=category, is_active=active,
        is_featured=featured, material=material,
    )
    ProductVariant.objects.create(
        product=product, sku=sku or f"SKU-{slug}", mrp=mrp,
        selling_price=price, is_default=True,
    )
    return product


class ModelTests(TestCase):
    def setUp(self):
        self.cat = Category.objects.create(name="Mugs", slug="mugs")

    def test_discount_percent(self):
        p = make_product(self.cat, "Mug", "mug", mrp=1000, price=800)
        self.assertEqual(p.discount_percent, 20)

    def test_default_variant_is_returned(self):
        p = make_product(self.cat, "Mug", "mug")
        self.assertEqual(p.default_variant.sku, "SKU-mug")

    def test_selling_price_cannot_exceed_mrp(self):
        p = Product.objects.create(name="Bad", slug="bad", category=self.cat)
        with self.assertRaises(IntegrityError), transaction.atomic():
            ProductVariant.objects.create(product=p, sku="BAD-1", mrp=100, selling_price=200)

    def test_sku_must_be_unique(self):
        make_product(self.cat, "A", "a", sku="DUP-1")
        with self.assertRaises(IntegrityError), transaction.atomic():
            make_product(self.cat, "B", "b", sku="DUP-1")


class ViewTests(TestCase):
    def setUp(self):
        self.cat = Category.objects.create(name="Mugs", slug="mugs")
        self.cheap = make_product(self.cat, "Cheap Mug", "cheap-mug", mrp=400, price=300)
        self.pricey = make_product(self.cat, "Pricey Mug", "pricey-mug", mrp=2000, price=1500,
                                   material="porcelain")
        self.draft = make_product(self.cat, "Draft Mug", "draft-mug", active=False)

    def test_home_page_loads(self):
        r = self.client.get(reverse("home"))
        self.assertEqual(r.status_code, 200)

    def test_category_page_hides_draft_products(self):
        r = self.client.get(reverse("category", args=["mugs"]))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Cheap Mug")
        self.assertNotContains(r, "Draft Mug")

    def test_unknown_category_is_404(self):
        r = self.client.get(reverse("category", args=["nope"]))
        self.assertEqual(r.status_code, 404)

    def test_price_filter(self):
        r = self.client.get(reverse("category", args=["mugs"]), {"min_price": "1000"})
        self.assertContains(r, "Pricey Mug")
        self.assertNotContains(r, "Cheap Mug")

    def test_material_filter(self):
        r = self.client.get(reverse("category", args=["mugs"]), {"material": "porcelain"})
        self.assertContains(r, "Pricey Mug")
        self.assertNotContains(r, "Cheap Mug")

    def test_price_sort_low_to_high(self):
        r = self.client.get(reverse("category", args=["mugs"]), {"sort": "price_low"})
        names = [p.name for p in r.context["products"]]
        self.assertEqual(names, ["Cheap Mug", "Pricey Mug"])

    def test_bad_filter_values_do_not_crash(self):
        r = self.client.get(reverse("category", args=["mugs"]),
                            {"min_price": "abc", "sort": "hack", "page": "zzz"})
        self.assertIn(r.status_code, (200, 404))   # 404 for an invalid page number

    def test_product_page_loads(self):
        r = self.client.get(reverse("product", args=["cheap-mug"]))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Cheap Mug")

    def test_draft_product_page_is_404(self):
        r = self.client.get(reverse("product", args=["draft-mug"]))
        self.assertEqual(r.status_code, 404)

    def test_bad_variant_param_falls_back_to_default(self):
        r = self.client.get(reverse("product", args=["cheap-mug"]), {"variant": "99999"})
        self.assertEqual(r.status_code, 200)


class QueryCountTests(TestCase):
    def test_category_page_does_not_run_a_query_per_product(self):
        cat = Category.objects.create(name="Bowls", slug="bowls")
        for i in range(10):
            make_product(cat, f"Bowl {i}", f"bowl-{i}")

        with CaptureQueriesContext(connection) as ctx:
            self.client.get(reverse("category", args=["bowls"]))

        # 10 products should NOT mean 10+ extra queries
        self.assertLess(len(ctx), 15, f"Too many queries: {len(ctx)}")