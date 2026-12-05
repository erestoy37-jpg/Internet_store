from django.db.models import Min, Q
from rest_framework import filters, viewsets
from django_filters.rest_framework import DjangoFilterBackend

from ..models import Attribute, Brand, Category, Product
from .filters import ProductFilter
from .serializers import (AttributeSerializer, BrandSerializer, CategorySerializer,
                          ProductDetailSerializer, ProductListSerializer)


class ProductOrdering(filters.OrderingFilter):
    """?ordering=price | -price | new | name | -name (короткі імена замість полів БД)."""
    mapping = {"price": "sort_price", "-price": "-sort_price", "new": "-created_at",
               "name": "name", "-name": "-name"}

    def get_ordering(self, request, queryset, view):
        param = request.query_params.get(self.ordering_param)
        if param:
            fields = [self.mapping[p] for p in (x.strip() for x in param.split(",")) if p in self.mapping]
            if fields:
                return fields
        return self.get_default_ordering(view)


class CategoryViewSet(viewsets.ReadOnlyModelViewSet):
    """Категорії товарів."""
    queryset = Category.objects.all()
    serializer_class = CategorySerializer
    lookup_field = "slug"
    pagination_class = None


class BrandViewSet(viewsets.ReadOnlyModelViewSet):
    """Виробники."""
    queryset = Brand.objects.all()
    serializer_class = BrandSerializer
    lookup_field = "slug"
    pagination_class = None


class AttributeViewSet(viewsets.ReadOnlyModelViewSet):
    """Характеристики зі значеннями (для побудови фільтрів)."""
    queryset = Attribute.objects.filter(use_in_filter=True).prefetch_related("values")
    serializer_class = AttributeSerializer
    lookup_field = "slug"
    pagination_class = None


class ProductViewSet(viewsets.ReadOnlyModelViewSet):
    """Каталог товарів: пошук, фільтри, сортування, пагінація."""
    lookup_field = "slug"
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, ProductOrdering]
    filterset_class = ProductFilter
    search_fields = ["name", "description", "sku"]
    ordering = ["-created_at"]

    def get_queryset(self):
        return (Product.objects.filter(is_active=True)
                .select_related("category", "brand")
                .prefetch_related("variants", "images", "attribute_values__attribute")
                # sort_price - найменша ціна серед активних розмірів;
                # товари без активних розмірів у каталозі не показуємо
                .annotate(sort_price=Min("variants__price", filter=Q(variants__is_active=True)))
                .filter(sort_price__isnull=False))

    def get_serializer_class(self):
        return ProductDetailSerializer if self.action == "retrieve" else ProductListSerializer