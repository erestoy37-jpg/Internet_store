from rest_framework import serializers

from ..models import (Attribute, AttributeValue, Brand, Category, Product,
                      ProductVariant)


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