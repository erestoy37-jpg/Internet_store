from django.test import TestCase
from django.urls import reverse

from .models import (Attribute, AttributeValue, Brand, Category, Product,
                     ProductVariant)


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