from rest_framework import serializers

from ..models import (Attribute, AttributeValue, Brand, Category, Order, OrderItem,
                      Product, ProductVariant)


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ("id", "name", "slug", "color1", "color2")


class BrandSerializer(serializers.ModelSerializer):
    class Meta:
        model = Brand
        fields = ("id", "name", "slug", "logo", "description")


class AttributeValueSerializer(serializers.ModelSerializer):
    class Meta:
        model = AttributeValue
        fields = ("id", "value")


class AttributeSerializer(serializers.ModelSerializer):
    """Характеристика зі всіма значеннями - з цього будується панель фільтрів."""
    values = AttributeValueSerializer(many=True, read_only=True)

    class Meta:
        model = Attribute
        fields = ("id", "name", "slug", "values")


class VariantSerializer(serializers.ModelSerializer):
    discount = serializers.IntegerField(read_only=True)
    can_buy = serializers.BooleanField(read_only=True)
    availability_label = serializers.CharField(source="get_availability_display", read_only=True)

    class Meta:
        model = ProductVariant
        fields = ("id", "size", "sku", "price", "old_price", "discount",
                  "availability", "availability_label", "can_buy")


class ProductListSerializer(serializers.ModelSerializer):
    """Коротка картка товару для списків (каталог, головна)."""
    category = CategorySerializer(read_only=True)
    brand = BrandSerializer(read_only=True)
    variants = serializers.SerializerMethodField()
    price_from = serializers.DecimalField(source="min_price", max_digits=10,
                                          decimal_places=2, read_only=True)
    has_price_range = serializers.BooleanField(read_only=True)
    discount = serializers.IntegerField(read_only=True)
    can_buy = serializers.BooleanField(read_only=True)
    badge_label = serializers.CharField(source="get_badge_display", read_only=True)

    class Meta:
        model = Product
        fields = ("id", "name", "slug", "category", "brand", "badge", "badge_label",
                  "is_hit", "image", "price_from", "has_price_range", "discount",
                  "can_buy", "variants")

    def get_variants(self, obj):
        return VariantSerializer(obj.active_variants, many=True, context=self.context).data


class ProductDetailSerializer(ProductListSerializer):
    """Повна картка товару: опис, галерея, характеристики."""
    gallery = serializers.SerializerMethodField()
    attributes = serializers.SerializerMethodField()

    class Meta(ProductListSerializer.Meta):
        fields = ProductListSerializer.Meta.fields + (
            "sku", "material", "description", "gallery", "attributes")

    def get_gallery(self, obj):
        request = self.context.get("request")
        urls = obj.gallery
        return [request.build_absolute_uri(u) for u in urls] if request else urls

    def get_attributes(self, obj):
        return [{"id": attr.id, "name": attr.name, "slug": attr.slug, "values": vals}
                for attr, vals in obj.attribute_groups]


# --- Кошик -----------------------------------------------------------------

class CartItemSerializer(serializers.Serializer):
    """Один рядок кошика (дані беремо з Cart: словник variant/product/quantity/total)."""
    variant = VariantSerializer(read_only=True)
    product = serializers.SerializerMethodField()
    quantity = serializers.IntegerField(read_only=True)
    total = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    def get_product(self, item):
        product = item["product"]
        image = product.image.url if product.image else None
        request = self.context.get("request")
        if image and request:
            image = request.build_absolute_uri(image)
        return {"id": product.id, "name": product.name, "slug": product.slug, "image": image}


class CartSerializer(serializers.Serializer):
    items = CartItemSerializer(many=True, read_only=True)
    count = serializers.IntegerField(read_only=True)
    total = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)


class CartAddSerializer(serializers.Serializer):
    variant_id = serializers.IntegerField(min_value=1)
    quantity = serializers.IntegerField(min_value=1, max_value=99, default=1)

    def validate(self, attrs):
        variant = (ProductVariant.objects.select_related("product")
                   .filter(pk=attrs["variant_id"], is_active=True, product__is_active=True)
                   .first())
        if variant is None:
            raise serializers.ValidationError({"variant_id": "Такого розміру не існує."})
        if not variant.can_buy:
            raise serializers.ValidationError({"variant_id": "Цього розміру немає в наявності."})
        attrs["variant"] = variant
        return attrs


class CartSetSerializer(serializers.Serializer):
    quantity = serializers.IntegerField(min_value=0, max_value=99)


# --- Замовлення --------------------------------------------------------------

class OrderItemSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)
    product_slug = serializers.CharField(source="product.slug", read_only=True)
    total = serializers.SerializerMethodField()

    class Meta:
        model = OrderItem
        fields = ("product_name", "product_slug", "size", "price", "quantity", "total")

    def get_total(self, obj):
        return f"{obj.price * obj.quantity:.2f}"


class OrderSerializer(serializers.ModelSerializer):
    """І для створення (поля покупця), і для відповіді (разом із товарами й сумою)."""
    items = OrderItemSerializer(many=True, read_only=True)
    total = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = Order
        fields = ("id", "status", "status_label", "created_at", "full_name", "phone",
                  "email", "city", "address", "comment", "total", "items")
        read_only_fields = ("id", "status", "created_at")