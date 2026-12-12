import re

from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils.html import format_html
from .utils import to_webp

_HEX_COLOR = re.compile(r"^#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?$")

class WebPImageMixin:
    """Конвертує нові завантажені зображення у webp перед збереженням."""
    webp_fields = ("image",)

    def save(self, *args, **kwargs):
        for name in self.webp_fields:
            f = getattr(self, name)
            # _committed == False → файл щойно завантажили і ще не зберегли
            if f and not f._committed and not f.name.lower().endswith(".webp"):
                new_name, content = to_webp(f)
                f.save(new_name, content, save=False)
        super().save(*args, **kwargs)

class Category(models.Model):
    name = models.CharField("Назва", max_length=100)
    slug = models.SlugField("Slug (для адреси)", unique=True)
    color1 = models.CharField("Колір 1", max_length=7, default="#26366b")
    color2 = models.CharField("Колір 2", max_length=7, default="#5d6fc0")
    order = models.PositiveSmallIntegerField("Порядок", default=0)

    class Meta:
        ordering = ["order", "name"]
        verbose_name = "Категорія"
        verbose_name_plural = "Категорії"

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("catalog_category", args=[self.slug])
    @property
    def hue(self):
        return self.pk % 6
    @property
    def style_attr(self):
        """Готовий атрибут style="--c1:...;--c2:..." для плитки категорії.
        Колір береться лише якщо це коректний hex (#abc або #aabbcc), інакше - стандартний."""
        c1 = self.color1 if _HEX_COLOR.match(self.color1 or "") else "#26366b"
        c2 = self.color2 if _HEX_COLOR.match(self.color2 or "") else "#5d6fc0"
        return format_html('style="--c1:{};--c2:{}"', c1, c2)

class Brand(WebPImageMixin, models.Model):
    webp_fields = ("logo",)   # логотип теж конвертується у webp

    name = models.CharField("Назва", max_length=100)
    slug = models.SlugField("Slug (для адреси)", unique=True)
    logo = models.ImageField("Логотип", upload_to="brands/", blank=True, null=True)
    description = models.TextField("Опис", blank=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Виробник"
        verbose_name_plural = "Виробники"

    def __str__(self):
        return self.name

class Attribute(models.Model):
    """Характеристика товару: Сезон, Наповнювач, Щільність тощо."""
    name = models.CharField("Назва", max_length=100)
    slug = models.SlugField("Slug (для адреси)", unique=True)
    order = models.PositiveSmallIntegerField("Порядок", default=0)
    use_in_filter = models.BooleanField("Показувати у фільтрах каталогу", default=True)

    class Meta:
        ordering = ["order", "name"]
        verbose_name = "Характеристика"
        verbose_name_plural = "Характеристики"

    def __str__(self):
        return self.name


class AttributeValue(models.Model):
    """Значення характеристики: Зимова, Верблюжа вовна, 300 г/м² тощо."""
    attribute = models.ForeignKey(Attribute, on_delete=models.CASCADE,
                                  related_name="values", verbose_name="Характеристика")
    value = models.CharField("Значення", max_length=100)
    order = models.PositiveSmallIntegerField("Порядок", default=0)

    class Meta:
        ordering = ["attribute__order", "attribute__name", "order", "value"]
        verbose_name = "Значення характеристики"
        verbose_name_plural = "Значення характеристик"
        constraints = [
            models.UniqueConstraint(fields=["attribute", "value"], name="uniq_attribute_value"),
        ]

    def __str__(self):
        return f"{self.attribute.name}: {self.value}"


class Product(WebPImageMixin, models.Model):
    BADGES = [
        ("", "Без мітки"),
        ("new", "Новинка"),
        ("limited", "Лімітовано"),
        ("preorder", "Під замовлення"),
    ]
    category = models.ForeignKey(Category, on_delete=models.PROTECT,
                                 related_name="products", verbose_name="Категорія")
    brand = models.ForeignKey("Brand", on_delete=models.SET_NULL, null=True, blank=True,
                              related_name="products", verbose_name="Виробник")
    sku = models.CharField("Артикул", max_length=50, blank=True)
    badge = models.CharField("Мітка", max_length=10, choices=BADGES, blank=True)
    name = models.CharField("Назва", max_length=200)
    slug = models.SlugField("Slug (для адреси)", unique=True)
    description = models.TextField("Опис", blank=True)
    material = models.CharField("Тканина", max_length=100, blank=True)
    attribute_values = models.ManyToManyField("AttributeValue", blank=True,
                                              related_name="products",
                                              verbose_name="Характеристики")
    image = models.ImageField("Фото", upload_to="products/", blank=True, null=True)
    is_hit = models.BooleanField("Хіт продажу", default=False)
    is_active = models.BooleanField("Показувати на сайті", default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Товар"
        verbose_name_plural = "Товари"

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("product_detail", args=[self.slug])

    @property
    def active_variants(self):
        """Активні розміри. Використовує prefetch_related("variants"), якщо він є."""
        return [v for v in self.variants.all() if v.is_active]

    @property
    def default_variant(self):
        """Найдешевший розмір (серед доступних до покупки, якщо такі є)."""
        variants = self.active_variants
        pool = [v for v in variants if v.can_buy] or variants
        return min(pool, key=lambda v: v.price) if pool else None

    @property
    def single_variant(self):
        """Єдиний розмір, якщо він один (тоді «Купити» можна показати прямо в картці)."""
        variants = self.active_variants
        return variants[0] if len(variants) == 1 else None

    @property
    def min_price(self):
        v = self.default_variant
        return v.price if v else None

    @property
    def has_price_range(self):
        return len({v.price for v in self.active_variants}) > 1

    @property
    def discount(self):
        """Найбільша знижка серед розмірів (для мітки −N% на картці)."""
        return max((v.discount for v in self.active_variants), default=0)

    @property
    def can_buy(self):
        return any(v.can_buy for v in self.active_variants)

    @property
    def attribute_groups(self):
        """[(Характеристика, [значення, ...]), ...] для сторінки товару.
        Для економії запитів у view робіть prefetch_related("attribute_values__attribute")."""
        groups = {}
        for v in self.attribute_values.all():
            groups.setdefault(v.attribute, []).append(v.value)
        return list(groups.items())

    @property
    def gallery(self):
        urls = []
        if self.image:
            urls.append(self.image.url)
        urls += [i.image.url for i in self.images.all()]
        return urls

class ProductVariant(models.Model):
    AVAILABILITY = [
        ("in_stock", "В наявності"),
        ("preorder", "Під замовлення"),
        ("out", "Немає в наявності"),
    ]

    product = models.ForeignKey(Product, on_delete=models.CASCADE,
                                related_name="variants", verbose_name="Товар")
    size = models.CharField("Розмір", max_length=100, help_text="Напр.: Євро 200×210")
    sku = models.CharField("Артикул", max_length=50, blank=True)
    price = models.DecimalField("Ціна", max_digits=10, decimal_places=2)
    old_price = models.DecimalField("Стара ціна", max_digits=10, decimal_places=2,
                                    null=True, blank=True)
    availability = models.CharField("Наявність", max_length=10,
                                    choices=AVAILABILITY, default="in_stock")
    is_active = models.BooleanField("Показувати", default=True)
    order = models.PositiveSmallIntegerField("Порядок", default=0)

    class Meta:
        ordering = ["order", "id"]
        verbose_name = "Розмір (варіант)"
        verbose_name_plural = "Розміри (варіанти)"
        constraints = [
            models.UniqueConstraint(fields=["product", "size"], name="uniq_variant_size"),
        ]

    def __str__(self):
        return f"{self.product} - {self.size}"

    @property
    def discount(self):
        if self.old_price and self.old_price > self.price:
            return int(round((1 - self.price / self.old_price) * 100))
        return 0

    @property
    def can_buy(self):
        return self.is_active and self.availability != "out"

class ProductImage(WebPImageMixin, models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE,
                                related_name="images", verbose_name="Товар")
    image = models.ImageField("Фото", upload_to="products/")
    order = models.PositiveSmallIntegerField("Порядок", default=0)

    class Meta:
        ordering = ["order", "id"]
        verbose_name = "Додаткове фото"
        verbose_name_plural = "Додаткові фото"

    def __str__(self):
        return f"Фото для {self.product}"

class Order(models.Model):
    STATUSES = [
        ("new", "Нове"),
        ("processing", "В обробці"),
        ("shipped", "Відправлено"),
        ("done", "Виконано"),
        ("canceled", "Скасовано"),
    ]
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                             on_delete=models.SET_NULL, verbose_name="Користувач")
    full_name = models.CharField("ПІБ", max_length=150)
    phone = models.CharField("Телефон", max_length=20)
    email = models.EmailField("Email", blank=True)
    city = models.CharField("Місто", max_length=100)
    address = models.CharField("Відділення / адреса", max_length=255)
    comment = models.TextField("Коментар", blank=True)
    status = models.CharField("Статус", max_length=20, choices=STATUSES, default="new")
    created_at = models.DateTimeField("Створено", auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Замовлення"
        verbose_name_plural = "Замовлення"

    def __str__(self):
        return f"Замовлення №{self.pk}"

    @property
    def total(self):
        return sum(i.price * i.quantity for i in self.items.all())


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, verbose_name="Товар")
    variant = models.ForeignKey("ProductVariant", on_delete=models.SET_NULL, null=True, blank=True,
                                verbose_name="Розмір (варіант)")
    size = models.CharField("Розмір", max_length=100, blank=True)  # знімок на момент покупки
    price = models.DecimalField("Ціна", max_digits=10, decimal_places=2)
    quantity = models.PositiveIntegerField("Кількість", default=1)

    def __str__(self):
        size = f" ({self.size})" if self.size else ""
        return f"{self.product}{size} × {self.quantity}"

# Create your models here.