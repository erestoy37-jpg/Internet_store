from django.contrib import admin
from .models import (Attribute, AttributeValue, Brand, Category, Order, OrderItem, Product, ProductImage, ProductVariant)


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "order")
    list_editable = ("order",)
    prepopulated_fields = {"slug": ("name",)}

@admin.register(Brand)
class BrandAdmin(admin.ModelAdmin):
    list_display = ("name", "slug")
    prepopulated_fields = {"slug": ("name",)}
    search_fields = ("name",)


class AttributeValueInline(admin.TabularInline):
    model = AttributeValue
    extra = 2
    fields = ("value", "order")


@admin.register(Attribute)
class AttributeAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "order", "use_in_filter")
    list_editable = ("order", "use_in_filter")
    prepopulated_fields = {"slug": ("name",)}
    inlines = [AttributeValueInline]


class ProductVariantInline(admin.TabularInline):
    model = ProductVariant
    extra = 0
    min_num = 1            # у товару має бути хоча б один розмір
    validate_min = True
    fields = ("size", "sku", "price", "old_price", "availability", "is_active", "order")

class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 3
    fields = ("image", "order")

@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "brand", "price_from", "badge", "is_hit", "is_active")
    list_filter = ("category", "brand", "badge", "is_hit", "is_active")
    list_editable = ("badge", "is_hit", "is_active")
    search_fields = ("name", "sku")
    prepopulated_fields = {"slug": ("name",)}
    filter_horizontal = ("attribute_values",)
    inlines = [ProductVariantInline, ProductImageInline]

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related("variants")

    @admin.display(description="Ціна від, ₴")
    def price_from(self, obj):
        return obj.min_price

class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ("product", "size", "price", "quantity")
    can_delete = False


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("id", "full_name", "phone", "status", "created_at")
    list_filter = ("status",)
    list_editable = ("status",)
    inlines = [OrderItemInline]

# Register your models here.