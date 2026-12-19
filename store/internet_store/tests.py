from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from .models import (Attribute, AttributeValue, Brand, Category, Order, OrderItem,
                     Product, ProductVariant)


class CatalogApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.blankets = Category.objects.create(name="Blankets", slug="blankets")
        cls.pillows = Category.objects.create(name="Pillows", slug="pillows")
        cls.tep = Brand.objects.create(name="TEP", slug="tep")
        cls.vital = Brand.objects.create(name="Vital", slug="vital")
        season = Attribute.objects.create(name="Season", slug="season")
        filler = Attribute.objects.create(name="Filler", slug="filler")
        cls.winter = AttributeValue.objects.create(attribute=season, value="Winter")
        cls.summer = AttributeValue.objects.create(attribute=season, value="Summer")
        cls.wool = AttributeValue.objects.create(attribute=filler, value="Wool")
        cls.bamboo = AttributeValue.objects.create(attribute=filler, value="Bamboo")

        cls.p1 = Product.objects.create(category=cls.blankets, brand=cls.tep, name="Wool blanket",
                                        slug="wool-blanket", sku="A1", is_hit=True)
        ProductVariant.objects.create(product=cls.p1, size="150", price=2000, old_price=2500, order=0)
        ProductVariant.objects.create(product=cls.p1, size="200", price=3000, order=1)
        cls.p1.attribute_values.set([cls.winter, cls.wool])

        cls.p2 = Product.objects.create(category=cls.blankets, brand=cls.vital, name="Bamboo blanket",
                                        slug="bamboo-blanket", sku="B2")
        ProductVariant.objects.create(product=cls.p2, size="std", price=1500)
        cls.p2.attribute_values.set([cls.summer, cls.bamboo])

        cls.p3 = Product.objects.create(category=cls.pillows, brand=cls.tep, name="Soft pillow",
                                        slug="soft-pillow")
        ProductVariant.objects.create(product=cls.p3, size="std", price=900)
        cls.p3.attribute_values.set([cls.winter, cls.bamboo])

        # товар без активних розмірів і неактивний товар в API не потрапляють
        cls.hidden = Product.objects.create(category=cls.pillows, name="No sizes", slug="no-sizes")
        inactive = Product.objects.create(category=cls.pillows, name="Inactive", slug="inactive",
                                          is_active=False)
        ProductVariant.objects.create(product=inactive, size="std", price=100)

    def names(self, response):
        return [p["slug"] for p in response.json()["results"]]

    def get(self, **params):
        return self.client.get(reverse("product-list"), params)

    def test_list_hides_products_without_sizes_and_inactive(self):
        r = self.get()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["count"], 3)
        self.assertNotIn("no-sizes", self.names(r))
        self.assertNotIn("inactive", self.names(r))

    def test_list_item_shape(self):
        item = next(p for p in self.get().json()["results"] if p["slug"] == "wool-blanket")
        self.assertEqual(item["price_from"], "2000.00")
        self.assertTrue(item["has_price_range"])
        self.assertEqual(item["discount"], 20)
        self.assertEqual(len(item["variants"]), 2)
        self.assertEqual(item["brand"]["slug"], "tep")

    def test_filter_category_and_brand(self):
        self.assertEqual(self.names(self.get(category="pillows")), ["soft-pillow"])
        self.assertEqual(sorted(self.names(self.get(brand="tep,vital"))),
                         ["bamboo-blanket", "soft-pillow", "wool-blanket"])
        self.assertEqual(self.names(self.get(brand="vital")), ["bamboo-blanket"])

    def test_filter_price_range(self):
        self.assertEqual(sorted(self.names(self.get(price_min=1000, price_max=2000))),
                         ["bamboo-blanket", "wool-blanket"])

    def test_filter_on_sale(self):
        self.assertEqual(self.names(self.get(on_sale="true")), ["wool-blanket"])

    def test_filter_attributes_or_within_group_and_between_groups(self):
        # одна характеристика: Winter АБО Summer
        both = self.get(attr=f"{self.winter.id},{self.summer.id}")
        self.assertEqual(sorted(self.names(both)),
                         ["bamboo-blanket", "soft-pillow", "wool-blanket"])
        # різні характеристики: Winter І Bamboo
        self.assertEqual(self.names(self.get(attr=f"{self.winter.id},{self.bamboo.id}")),
                         ["soft-pillow"])

    def test_filter_attr_garbage_returns_empty(self):
        self.assertEqual(self.get(attr="abc").json()["count"], 0)
        self.assertEqual(self.get(attr="99999").json()["count"], 0)

    def test_search(self):
        self.assertEqual(self.names(self.get(search="bamboo")), ["bamboo-blanket"])
        self.assertEqual(self.names(self.get(search="A1")), ["wool-blanket"])

    def test_ordering(self):
        self.assertEqual(self.names(self.get(ordering="price")),
                         ["soft-pillow", "bamboo-blanket", "wool-blanket"])
        self.assertEqual(self.names(self.get(ordering="-price"))[0], "wool-blanket")
        self.assertEqual(self.names(self.get(ordering="name"))[0], "bamboo-blanket")
        # невідоме поле ігнорується, помилки немає
        self.assertEqual(self.get(ordering="password").status_code, 200)

    def test_pagination(self):
        self.assertEqual(self.get(page=2).status_code, 404)   # на другій сторінці порожньо

    def test_detail(self):
        r = self.client.get(reverse("product-detail", args=["wool-blanket"]))
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertEqual(data["sku"], "A1")
        self.assertEqual({a["slug"] for a in data["attributes"]}, {"season", "filler"})
        self.assertEqual(data["gallery"], [])
        self.assertEqual(self.client.get(reverse("product-detail", args=["no-sizes"])).status_code, 404)

    def test_reference_endpoints(self):
        self.assertEqual(len(self.client.get(reverse("category-list")).json()), 2)
        self.assertEqual(len(self.client.get(reverse("brand-list")).json()), 2)
        attrs = self.client.get(reverse("attribute-list")).json()
        self.assertEqual({a["slug"] for a in attrs}, {"season", "filler"})
        self.assertEqual(len(attrs[0]["values"]), 2)

    def test_read_only(self):
        # змінювати товари через API не можна (лише читання)
        r = self.client.post(reverse("product-list"), {"name": "x"})
        self.assertIn(r.status_code, (401, 403, 405))
        r = self.client.delete(reverse("product-detail", args=["wool-blanket"]))
        self.assertIn(r.status_code, (401, 403, 405))

    def test_query_count_does_not_grow_with_products(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        with CaptureQueriesContext(connection) as before:
            self.get()
        for i in range(10):
            p = Product.objects.create(category=self.blankets, brand=self.tep,
                                       name=f"Extra {i}", slug=f"extra-{i}")
            ProductVariant.objects.create(product=p, size="std", price=500 + i)
            p.attribute_values.set([self.winter])
        with CaptureQueriesContext(connection) as after:
            self.get()
        self.assertEqual(len(before), len(after))   # немає N+1

class CartOrderApiTests(TestCase):
    """Кошик і замовлення через API. Клієнт перевіряє CSRF, як справжній браузер."""

    ORDER = {"full_name": "Іван Петренко", "phone": "+380501112233", "city": "Київ",
             "address": "Відділення №5", "email": "", "comment": ""}

    @classmethod
    def setUpTestData(cls):
        cat = Category.objects.create(name="Blankets", slug="blankets")
        cls.product = Product.objects.create(category=cat, name="Wool blanket", slug="wool")
        cls.v1 = ProductVariant.objects.create(product=cls.product, size="150", price=2000)
        cls.v2 = ProductVariant.objects.create(product=cls.product, size="200", price=3000,
                                               old_price=3500)
        cls.out = ProductVariant.objects.create(product=cls.product, size="250", price=4000,
                                                availability="out")
        cls.hidden = ProductVariant.objects.create(product=cls.product, size="300", price=5000,
                                                   is_active=False)
        other = Product.objects.create(category=cat, name="Off", slug="off", is_active=False)
        cls.inactive_product_variant = ProductVariant.objects.create(
            product=other, size="std", price=100)

    def setUp(self):
        cache.clear()      # лічильники throttle не переходять між тестами
        self.client = APIClient(enforce_csrf_checks=True)
        token = self.client.get(reverse("api-csrf")).json()["csrfToken"]
        self.client.credentials(HTTP_X_CSRFTOKEN=token)

    def add(self, variant, quantity=1):
        return self.client.post(reverse("api-cart-items"),
                                {"variant_id": variant.id, "quantity": quantity}, format="json")

    def cart(self):
        return self.client.get(reverse("api-cart")).json()

    # --- CSRF -----------------------------------------------------------------
    def test_csrf_endpoint_sets_cookie_and_returns_token(self):
        r = APIClient().get(reverse("api-csrf"))
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["csrfToken"])
        self.assertIn("csrftoken", r.cookies)

    def test_post_without_csrf_token_is_forbidden(self):
        bare = APIClient(enforce_csrf_checks=True)
        r = bare.post(reverse("api-cart-items"), {"variant_id": self.v1.id}, format="json")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(bare.get(reverse("api-cart")).json()["count"], 0)
        r = bare.post(reverse("order-list"), self.ORDER, format="json")
        self.assertEqual(r.status_code, 403)

    # --- Кошик ----------------------------------------------------------------
    def test_empty_cart(self):
        self.assertEqual(self.cart(), {"items": [], "count": 0, "total": "0.00"})

    def test_add_item_and_shape(self):
        r = self.add(self.v2, 2)
        self.assertEqual(r.status_code, 201)
        data = r.json()
        self.assertEqual(data["count"], 2)
        self.assertEqual(data["total"], "6000.00")
        item = data["items"][0]
        self.assertEqual(item["quantity"], 2)
        self.assertEqual(item["total"], "6000.00")
        self.assertEqual(item["variant"]["size"], "200")
        self.assertEqual(item["variant"]["discount"], 14)
        self.assertEqual(item["product"]["slug"], "wool")

    def test_adding_same_variant_accumulates_and_caps_at_99(self):
        self.add(self.v1, 60)
        self.assertEqual(self.add(self.v1, 60).json()["items"][0]["quantity"], 99)

    def test_cart_persists_between_requests(self):
        self.add(self.v1)
        self.assertEqual(self.cart()["count"], 1)

    def test_add_rejects_bad_input(self):
        url = reverse("api-cart-items")
        post = lambda body: self.client.post(url, body, format="json").status_code
        self.assertEqual(post({"variant_id": 999999}), 400)               # не існує
        self.assertEqual(post({"variant_id": self.out.id}), 400)          # немає в наявності
        self.assertEqual(post({"variant_id": self.hidden.id}), 400)       # розмір вимкнено
        self.assertEqual(post({"variant_id": self.inactive_product_variant.id}), 400)
        self.assertEqual(post({"variant_id": self.v1.id, "quantity": 0}), 400)
        self.assertEqual(post({"variant_id": self.v1.id, "quantity": 100}), 400)
        self.assertEqual(post({"variant_id": "abc"}), 400)
        self.assertEqual(post({}), 400)
        self.assertEqual(self.cart()["count"], 0)

    def test_update_quantity(self):
        self.add(self.v1)
        url = reverse("api-cart-item", args=[self.v1.id])
        r = self.client.patch(url, {"quantity": 5}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["count"], 5)
        self.assertEqual(r.json()["total"], "10000.00")
        self.assertEqual(self.client.patch(url, {"quantity": 100}, format="json").status_code, 400)
        self.assertEqual(self.client.patch(url, {"quantity": -1}, format="json").status_code, 400)

    def test_update_to_zero_removes_item(self):
        self.add(self.v1)
        url = reverse("api-cart-item", args=[self.v1.id])
        self.assertEqual(self.client.patch(url, {"quantity": 0}, format="json").json()["count"], 0)

    def test_update_and_delete_item_not_in_cart_is_404(self):
        url = reverse("api-cart-item", args=[self.v1.id])
        self.assertEqual(self.client.patch(url, {"quantity": 2}, format="json").status_code, 404)
        self.assertEqual(self.client.delete(url).status_code, 404)

    def test_delete_item_and_clear_cart(self):
        self.add(self.v1)
        self.add(self.v2)
        r = self.client.delete(reverse("api-cart-item", args=[self.v1.id]))
        self.assertEqual(r.json()["count"], 1)
        r = self.client.delete(reverse("api-cart"))
        self.assertEqual(r.json(), {"items": [], "count": 0, "total": "0.00"})

    def test_unavailable_items_disappear_from_cart(self):
        self.add(self.v1)
        self.add(self.v2)
        ProductVariant.objects.filter(pk=self.v1.pk).update(availability="out")
        data = self.cart()
        self.assertEqual([i["variant"]["id"] for i in data["items"]], [self.v2.id])
        self.assertEqual(data["total"], "3000.00")

    # --- Замовлення -------------------------------------------------------------
    def test_create_order_from_cart(self):
        self.add(self.v1, 2)
        self.add(self.v2)
        r = self.client.post(reverse("order-list"), self.ORDER, format="json")
        self.assertEqual(r.status_code, 201)
        data = r.json()
        self.assertEqual(data["total"], "7000.00")
        self.assertEqual(data["status"], "new")
        self.assertEqual(len(data["items"]), 2)
        order = Order.objects.get()
        self.assertIsNone(order.user)
        self.assertEqual(order.full_name, "Іван Петренко")
        sizes = {i.size: (i.price, i.quantity) for i in order.items.all()}
        self.assertEqual(sizes["150"][1], 2)
        self.assertEqual(sizes["200"][0], 3000)
        self.assertEqual(self.cart()["count"], 0)                   # кошик очищено
        self.assertEqual(self.client.session["last_order"], order.pk)

    def test_order_prices_are_a_snapshot(self):
        self.add(self.v1)
        self.client.post(reverse("order-list"), self.ORDER, format="json")
        ProductVariant.objects.filter(pk=self.v1.pk).update(price=9999)
        self.assertEqual(OrderItem.objects.get().price, 2000)

    def test_order_with_empty_cart_is_rejected(self):
        r = self.client.post(reverse("order-list"), self.ORDER, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("cart", r.json())
        self.assertEqual(Order.objects.count(), 0)

    def test_order_only_with_unavailable_items_is_rejected(self):
        self.add(self.v1)
        ProductVariant.objects.filter(pk=self.v1.pk).update(availability="out")
        r = self.client.post(reverse("order-list"), self.ORDER, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(Order.objects.count(), 0)

    def test_order_requires_customer_fields(self):
        self.add(self.v1)
        bad = dict(self.ORDER, full_name="")
        r = self.client.post(reverse("order-list"), bad, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("full_name", r.json())
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(self.cart()["count"], 1)                   # кошик не втрачено

    def test_client_cannot_set_status_or_user(self):
        self.add(self.v1)
        evil = dict(self.ORDER, status="done", user=1, id=777)
        r = self.client.post(reverse("order-list"), evil, format="json")
        self.assertEqual(r.status_code, 201)
        order = Order.objects.get()
        self.assertEqual(order.status, "new")
        self.assertNotEqual(order.pk, 777)
        self.assertIsNone(order.user)

    def test_authenticated_user_is_linked_and_sees_only_own_orders(self):
        alice = User.objects.create_user("alice", password="pw")
        bob = User.objects.create_user("bob", password="pw")
        self.client.force_login(alice)
        self.add(self.v1)
        r = self.client.post(reverse("order-list"), self.ORDER, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(Order.objects.get().user, alice)
        mine = self.client.get(reverse("order-list")).json()
        self.assertEqual(mine["count"], 1)
        order_id = mine["results"][0]["id"]
        self.assertEqual(self.client.get(reverse("order-detail", args=[order_id])).status_code, 200)

        self.client.force_login(bob)
        self.assertEqual(self.client.get(reverse("order-list")).json()["count"], 0)
        self.assertEqual(self.client.get(reverse("order-detail", args=[order_id])).status_code, 404)

    def test_anonymous_cannot_list_orders(self):
        r = self.client.get(reverse("order-list"))
        self.assertIn(r.status_code, (401, 403))

    def test_order_creation_is_throttled(self):
        for _ in range(20):
            self.add(self.v1)
            self.assertEqual(
                self.client.post(reverse("order-list"), self.ORDER, format="json").status_code, 201)
        self.add(self.v1)
        self.assertEqual(
            self.client.post(reverse("order-list"), self.ORDER, format="json").status_code, 429)


class SiteCheckoutTests(TestCase):
    """Оформлення замовлення на сайті тепер іде через той самий сервіс, що й API."""

    def test_site_checkout_creates_order(self):
        cat = Category.objects.create(name="C", slug="c")
        p = Product.objects.create(category=cat, name="P", slug="p")
        v = ProductVariant.objects.create(product=p, size="std", price=1000)
        self.client.post(reverse("cart_add"), {"variant_id": v.id, "quantity": 2})
        r = self.client.post(reverse("checkout"), {
            "full_name": "Іван", "phone": "+380", "city": "Київ", "address": "НП 1",
            "email": "", "comment": ""})
        self.assertEqual(r.status_code, 302)
        order = Order.objects.get()
        self.assertEqual(order.total, 2000)
        self.assertEqual(order.items.get().size, "std")
        self.assertEqual(self.client.get(reverse("cart")).context["cart_count"], 0)


class CatalogFiltersPageTests(TestCase):
    """Панель фільтрів на сторінці каталогу: фільтрація, лічильники, чіпси."""

    @classmethod
    def setUpTestData(cls):
        cls.blankets = Category.objects.create(name="Blankets", slug="blankets")
        cls.pillows = Category.objects.create(name="Pillows", slug="pillows")
        cls.tep = Brand.objects.create(name="TEP", slug="tep")
        cls.vital = Brand.objects.create(name="Vital", slug="vital")
        cls.unused = Brand.objects.create(name="Unused", slug="unused")
        season = Attribute.objects.create(name="Season", slug="season", order=1)
        filler = Attribute.objects.create(name="Filler", slug="filler", order=2)
        hidden = Attribute.objects.create(name="Internal", slug="internal", use_in_filter=False)
        cls.winter = AttributeValue.objects.create(attribute=season, value="Winter")
        cls.summer = AttributeValue.objects.create(attribute=season, value="Summer")
        cls.wool = AttributeValue.objects.create(attribute=filler, value="Wool")
        cls.bamboo = AttributeValue.objects.create(attribute=filler, value="Bamboo")
        cls.secret = AttributeValue.objects.create(attribute=hidden, value="Secret")

        def make(name, category, brand, price, values, old=None):
            p = Product.objects.create(category=category, brand=brand, name=name, slug=name.lower())
            ProductVariant.objects.create(product=p, size="std", price=price, old_price=old)
            p.attribute_values.set(values)
            return p

        make("Wool", cls.blankets, cls.tep, 2000, [cls.winter, cls.wool, cls.secret], old=2500)
        make("Bamboo", cls.blankets, cls.vital, 1500, [cls.summer, cls.bamboo])
        make("Pillow", cls.pillows, cls.tep, 900, [cls.winter, cls.bamboo])
        # без активних розмірів у каталозі й у лічильниках його немає
        ghost = Product.objects.create(category=cls.pillows, brand=cls.vital, name="Ghost", slug="ghost")
        ghost.attribute_values.set([cls.summer, cls.wool])

    def page(self, path="/catalog/", **params):
        return self.client.get(path, params)

    def slugs(self, response):
        return sorted(p.slug for p in response.context["products"])

    def counts(self, response):
        f = response.context["facets"]
        return ({b["obj"].slug: b["count"] for b in f["brands"]},
                {v["obj"].value: v["count"] for g in f["attributes"] for v in g["values"]})

    def test_page_without_filters(self):
        r = self.page()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.slugs(r), ["bamboo", "pillow", "wool"])
        self.assertEqual(r.context["chips"], [])
        brands, values = self.counts(r)
        self.assertEqual(brands, {"tep": 2, "vital": 1})          # Unused і Ghost не враховані
        self.assertEqual(values, {"Winter": 2, "Summer": 1, "Wool": 1, "Bamboo": 2})
        self.assertEqual(r.context["facets"]["price"], {"min": 900, "max": 2000})

    def test_hidden_attribute_not_in_panel(self):
        names = [g["attribute"].name for g in self.page().context["facets"]["attributes"]]
        self.assertEqual(names, ["Season", "Filler"])

    def test_filter_by_brand(self):
        self.assertEqual(self.slugs(self.page(brand="tep")), ["pillow", "wool"])
        self.assertEqual(self.slugs(self.client.get("/catalog/?brand=tep&brand=vital")),
                         ["bamboo", "pillow", "wool"])

    def test_filter_by_price(self):
        self.assertEqual(self.slugs(self.page(price_min=1000, price_max=1800)), ["bamboo"])
        self.assertEqual(self.slugs(self.page(price_max=1000)), ["pillow"])

    def test_reversed_price_range_is_swapped(self):
        self.assertEqual(self.slugs(self.page(price_min=1800, price_max=1000)), ["bamboo"])

    def test_filter_by_attributes_or_within_group_and_between_groups(self):
        either = self.client.get(f"/catalog/?f={self.winter.id}&f={self.summer.id}")
        self.assertEqual(self.slugs(either), ["bamboo", "pillow", "wool"])
        both = self.client.get(f"/catalog/?f={self.winter.id}&f={self.bamboo.id}")
        self.assertEqual(self.slugs(both), ["pillow"])

    def test_filters_combine_with_category_sale_search_and_sort(self):
        self.assertEqual(self.slugs(self.page("/catalog/blankets/", brand="tep")), ["wool"])
        self.assertEqual(self.slugs(self.page(sale=1, brand="tep")), ["wool"])
        self.assertEqual(self.slugs(self.page(sale=1, brand="vital")), [])
        self.assertEqual(self.slugs(self.page(q="o", brand="tep")), ["pillow", "wool"])
        r = self.page(brand="tep", sort="price")
        self.assertEqual([p.slug for p in r.context["products"]], ["pillow", "wool"])

    def test_counts_ignore_own_group_but_respect_other_filters(self):
        # вибрано виробника TEP: бренди рахуються без урахування бренда (vital лишається 1),
        # а значення характеристик - лише серед товарів TEP
        r = self.page(brand="tep")
        brands, values = self.counts(r)
        self.assertEqual(brands, {"tep": 2, "vital": 1})
        self.assertEqual(values, {"Winter": 2, "Wool": 1, "Bamboo": 1})   # Summer серед TEP немає

    def test_counts_within_selected_attribute_group_show_alternatives(self):
        # вибрано Winter: інші значення Season (Summer) показуються з лічильником «якби вибрали»
        r = self.client.get(f"/catalog/?f={self.winter.id}")
        _, values = self.counts(r)
        self.assertEqual(values["Winter"], 2)
        self.assertEqual(values["Summer"], 1)
        # а Filler рахується лише серед зимових товарів
        self.assertEqual((values["Wool"], values["Bamboo"]), (1, 1))

    def test_selected_option_with_zero_results_stays_visible_and_checked(self):
        r = self.client.get(f"/catalog/?f={self.summer.id}&f={self.wool.id}")
        self.assertEqual(self.slugs(r), [])
        checked = [v["obj"].value for g in r.context["facets"]["attributes"]
                   for v in g["values"] if v["checked"]]
        self.assertEqual(sorted(checked), ["Summer", "Wool"])
        self.assertContains(r, "Нічого не знайдено")

    def test_chips_and_reset_url(self):
        r = self.client.get(f"/catalog/blankets/?brand=tep&f={self.winter.id}&price_min=100&q=o&sort=price")
        labels = [label for label, _ in r.context["chips"]]
        self.assertEqual(labels, ["TEP", "Season: Winter", "Ціна від 100 ₴"])
        urls = dict(r.context["chips"])
        self.assertNotIn("brand=tep", urls["TEP"])
        self.assertIn(f"f={self.winter.id}", urls["TEP"])            # інші фільтри збережено
        self.assertIn("q=o", urls["TEP"])
        self.assertNotIn("price_min", urls["Ціна від 100 ₴"])
        reset = r.context["reset_url"]
        self.assertTrue(reset.startswith("/catalog/blankets/?"))
        self.assertIn("q=o", reset)
        self.assertIn("sort=price", reset)
        for key in ("brand=", "f=", "price_min="):
            self.assertNotIn(key, reset)

    def test_garbage_parameters_are_ignored(self):
        for query in ("f=abc", "f=99999", "f=", "brand=", "brand=nonexistent", "price_min=abc",
                      "price_max=NaN", "price_min=Infinity", "price_max=-5", "price_min=1e400",
                      "price_max=999999999999999999999999", "f=99999999999999999999"):
            r = self.client.get("/catalog/?" + query)
            self.assertEqual(r.status_code, 200, query)
        # неіснуючий виробник дає порожню видачу, а не помилку
        self.assertEqual(self.slugs(self.page(brand="nonexistent")), [])
        # сміття в цінах і значеннях просто ігнорується
        self.assertEqual(self.slugs(self.page(price_min="abc", f="abc")), ["bamboo", "pillow", "wool"])

    def test_form_renders_checked_state_and_hides_empty_options(self):
        r = self.page(brand="tep")
        self.assertContains(r, 'name="brand" value="tep" checked')
        self.assertNotContains(r, 'value="unused"')          # виробник без товарів не показується
        self.assertNotContains(r, f'value="{self.secret.id}"')   # характеристика поза фільтрами
        # вибране значення без результатів лишається в панелі й відмічене (щоб його можна було зняти)
        r = self.client.get(f"/catalog/?f={self.winter.id}&brand=vital")
        self.assertContains(r, f'name="f" value="{self.winter.id}" checked')


class SelectorsUnitTests(TestCase):
    def test_parse_price(self):
        from decimal import Decimal
        from .selectors import parse_price
        self.assertEqual(parse_price("1500"), Decimal("1500"))
        self.assertEqual(parse_price(" 12,5 "), Decimal("12.5"))
        for bad in (None, "", "abc", "-1", "NaN", "Infinity", "1e400", "100000000"):
            self.assertIsNone(parse_price(bad), bad)

    def test_parse_ints(self):
        from .selectors import parse_ints
        self.assertEqual(parse_ints(["1", "2", "x", "", "0", "-3", str(2 ** 40)]), {1, 2})


class NoNestedFormsTests(TestCase):
    """Вкладені <form> у HTML не працюють: сторінки з картками товарів не повинні їх мати."""

    def max_form_depth(self, html):
        from html.parser import HTMLParser

        class Parser(HTMLParser):
            depth = 0
            max_depth = 0

            def handle_starttag(self, tag, attrs):
                if tag == "form":
                    self.depth += 1
                    self.max_depth = max(self.max_depth, self.depth)

            def handle_endtag(self, tag):
                if tag == "form":
                    self.depth -= 1

        p = Parser()
        p.feed(html)
        return p.max_depth

    def test_catalog_and_home_have_no_nested_forms(self):
        cat = Category.objects.create(name="C", slug="c")
        p = Product.objects.create(category=cat, name="P", slug="p", is_hit=True)
        ProductVariant.objects.create(product=p, size="std", price=100)
        for url in ("/catalog/", "/catalog/?brand=x&f=1&price_min=5", "/"):
            html = self.client.get(url).content.decode()
            self.assertIn("<form", html)
            self.assertEqual(self.max_form_depth(html), 1, url)

    def test_catalog_filter_inputs_are_bound_to_the_form(self):
        cat = Category.objects.create(name="C", slug="c")
        brand = Brand.objects.create(name="B", slug="b")
        p = Product.objects.create(category=cat, brand=brand, name="P", slug="p")
        ProductVariant.objects.create(product=p, size="std", price=100)
        html = self.client.get("/catalog/").content.decode()
        self.assertIn('form="catalog-form" type="checkbox" name="brand"', html)
        self.assertIn('<select form="catalog-form" name="sort"', html)


class NoRawTemplateSyntaxTests(TestCase):
    """У HTML не повинно лишатись сирих {# ... #}, {% ... %} чи {{ ... }} (напр. багаторядкових коментарів)."""

    def test_pages_have_no_raw_template_syntax(self):
        cat = Category.objects.create(name="C", slug="c")
        brand = Brand.objects.create(name="B", slug="b")
        p = Product.objects.create(category=cat, brand=brand, name="P", slug="p", is_hit=True)
        ProductVariant.objects.create(product=p, size="std", price=100)
        for url in ("/", "/catalog/", "/catalog/c/", "/catalog/?brand=b&price_min=1", "/product/p/",
                    "/cart/", "/info/delivery/", "/login/", "/register/"):
            html = self.client.get(url).content.decode()
            for marker in ("{#", "#}", "{%", "%}", "{{", "}}"):
                self.assertNotIn(marker, html, f"{marker!r} у {url}")