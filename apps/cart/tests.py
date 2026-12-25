from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.catalogue.models import Category, Product, ProductVariant

from .models import Cart, CartItem
from .pricing import cart_totals

User = get_user_model()


class CartTests(TestCase):
    def setUp(self):
        cat = Category.objects.create(name="Mugs", slug="mugs")
        self.product = Product.objects.create(name="Mug", slug="mug", category=cat, is_active=True)
        self.variant = ProductVariant.objects.create(
            product=self.product, sku="M-1", mrp=500, selling_price=400, is_default=True)

    def add(self, qty=1, variant=None):
        return self.client.post(reverse("cart_add"), {
            "variant_id": (variant or self.variant).id, "quantity": qty})

    def totals(self):
        return self.client.get(reverse("cart")).context["totals"]

    def test_empty_cart_page_loads(self):
        r = self.client.get(reverse("cart"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Your cart is empty")

    def test_guest_can_add_and_see_item(self):
        self.add(2)
        r = self.client.get(reverse("cart"))
        self.assertContains(r, "Mug")
        self.assertEqual(r.context["totals"]["item_count"], 2)

    def test_quantity_is_capped_at_ten(self):
        self.add(8)
        self.add(8)
        self.assertEqual(CartItem.objects.get().quantity, 10)

    def test_invalid_quantities_are_rejected(self):
        for bad in ["0", "-3", "abc", "999", ""]:
            self.add(bad)
        self.assertEqual(CartItem.objects.count(), 0)

    def test_inactive_variant_cannot_be_added(self):
        self.variant.is_active = False
        self.variant.save()
        self.add(1)
        self.assertEqual(CartItem.objects.count(), 0)

    def test_draft_product_cannot_be_added(self):
        self.product.is_active = False
        self.product.save()
        self.add(1)
        self.assertEqual(CartItem.objects.count(), 0)

    def test_shipping_fee_and_free_shipping(self):
        self.add(1)                                   # 400 -> delivery is charged
        t = self.totals()
        self.assertEqual(int(t["shipping"]), 79)
        self.assertEqual(int(t["total"]), 479)
        self.add(2)                                   # 1200 -> free delivery
        t = self.totals()
        self.assertEqual(int(t["shipping"]), 0)
        self.assertEqual(int(t["total"]), 1200)
        self.assertEqual(t["progress"], 100)

    def test_update_and_remove(self):
        self.add(1)
        item = CartItem.objects.get()
        self.client.post(reverse("cart_update", args=[item.pk]), {"quantity": 4})
        item.refresh_from_db()
        self.assertEqual(item.quantity, 4)
        self.client.post(reverse("cart_remove", args=[item.pk]))
        self.assertEqual(CartItem.objects.count(), 0)

    def test_invalid_update_keeps_old_quantity(self):
        self.add(2)
        item = CartItem.objects.get()
        self.client.post(reverse("cart_update", args=[item.pk]), {"quantity": 99})
        item.refresh_from_db()
        self.assertEqual(item.quantity, 2)

    def test_save_for_later_leaves_the_total(self):
        self.add(1)
        item = CartItem.objects.get()
        self.client.post(reverse("cart_save", args=[item.pk]))
        r = self.client.get(reverse("cart"))
        self.assertEqual(r.context["totals"]["item_count"], 0)
        self.assertEqual(len(r.context["saved_items"]), 1)
        self.client.post(reverse("cart_save", args=[item.pk]))      # move back to cart
        self.assertEqual(self.totals()["item_count"], 1)

    def test_unavailable_item_is_not_counted(self):
        self.add(1)
        self.product.is_active = False
        self.product.save()
        r = self.client.get(reverse("cart"))
        self.assertEqual(r.context["totals"]["item_count"], 0)
        self.assertEqual(len(r.context["unavailable_items"]), 1)

    def test_cannot_touch_someone_elses_item(self):
        owner = User.objects.create_user(email="a@a.com", password="pass12345")
        cart = Cart.objects.create(user=owner)
        item = CartItem.objects.create(cart=cart, variant=self.variant, quantity=2)

        self.add(1)                                   # a different visitor (guest)
        r = self.client.post(reverse("cart_update", args=[item.pk]), {"quantity": 9})
        self.assertEqual(r.status_code, 404)
        self.assertEqual(self.client.post(reverse("cart_remove", args=[item.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("cart_save", args=[item.pk])).status_code, 404)
        item.refresh_from_db()
        self.assertEqual(item.quantity, 2)

    def test_guest_cart_merges_on_login(self):
        user = User.objects.create_user(email="b@b.com", password="pass12345")
        CartItem.objects.create(cart=Cart.objects.create(user=user), variant=self.variant, quantity=3)

        self.add(2)                                   # as a guest
        self.client.post(reverse("login"), {"username": "b@b.com", "password": "pass12345"})

        self.assertEqual(Cart.objects.filter(user__isnull=True).count(), 0)
        self.assertEqual(CartItem.objects.get(cart__user=user).quantity, 5)

    def test_navbar_count_is_available(self):
        self.add(3)
        r = self.client.get(reverse("home"))
        self.assertEqual(r.context["cart_count"], 3)

    def test_external_next_url_is_ignored(self):
        r = self.client.post(reverse("cart_add"), {
            "variant_id": "abc", "quantity": 1, "next": "https://evil.example.com/"})
        self.assertEqual(r.url, reverse("cart"))

    def test_add_requires_post(self):
        self.assertEqual(self.client.get(reverse("cart_add")).status_code, 405)