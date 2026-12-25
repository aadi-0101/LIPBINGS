from django.test import TestCase
from django.urls import reverse

from apps.catalogue.models import Category, Product, ProductVariant


def make(cat, name, slug, active=True):
    p = Product.objects.create(name=name, slug=slug, category=cat, is_active=active)
    ProductVariant.objects.create(product=p, sku=f"S-{slug}", mrp=500,
                                  selling_price=400, is_default=True)
    return p


class SearchTests(TestCase):
    def setUp(self):
        mugs = Category.objects.create(name="Mugs", slug="mugs")
        vases = Category.objects.create(name="Vases", slug="vases")
        make(mugs, "Blue Coffee Mug", "blue-mug")
        make(mugs, "Red Mug", "red-mug")
        make(vases, "Floral Vase", "floral-vase")
        make(mugs, "Secret Draft Mug", "draft-mug", active=False)

    def search(self, q):
        return self.client.get(reverse("search"), {"q": q})

    def test_finds_by_name(self):
        r = self.search("vase")
        self.assertContains(r, "Floral Vase")
        self.assertNotContains(r, "Blue Coffee Mug")

    def test_all_words_must_match(self):
        r = self.search("blue mug")
        self.assertContains(r, "Blue Coffee Mug")
        self.assertNotContains(r, "Red Mug")

    def test_synonym_cup_finds_mugs(self):
        self.assertContains(self.search("cup"), "Red Mug")

    def test_draft_products_are_hidden(self):
        self.assertNotContains(self.search("mug"), "Secret Draft Mug")

    def test_no_results_page(self):
        r = self.search("zzzz")
        self.assertContains(r, "No results")

    def test_empty_query_does_not_crash(self):
        self.assertEqual(self.search("").status_code, 200)

    def test_bad_page_number_does_not_crash(self):
        r = self.client.get(reverse("search"), {"q": "mug", "page": "abc"})
        self.assertEqual(r.status_code, 200)