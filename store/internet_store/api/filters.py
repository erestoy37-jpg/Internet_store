import django_filters
from django.db.models import Exists, F, OuterRef

from ..models import AttributeValue, Product, ProductVariant


class ProductFilter(django_filters.FilterSet):
    """Фільтри каталогу.

    /api/v1/products/?category=kovdry&brand=tep&brand=vital-textile
                     &price_min=1000&price_max=3000&on_sale=true
                     &attr=3&attr=7      (id значень характеристик)
    Значення однієї характеристики поєднуються через АБО, різні характеристики - через І.
    """
    category = django_filters.CharFilter(field_name="category__slug")
    brand = django_filters.BaseInFilter(field_name="brand__slug", lookup_expr="in")
    price_min = django_filters.NumberFilter(field_name="sort_price", lookup_expr="gte")
    price_max = django_filters.NumberFilter(field_name="sort_price", lookup_expr="lte")
    on_sale = django_filters.BooleanFilter(method="filter_on_sale")
    attr = django_filters.BaseInFilter(method="filter_attr", label="id значень характеристик")

    class Meta:
        model = Product
        fields = ["badge", "is_hit"]

    def filter_on_sale(self, queryset, name, value):
        if not value:
            return queryset
        discounted = ProductVariant.objects.filter(
            product=OuterRef("pk"), is_active=True, old_price__gt=F("price"))
        return queryset.filter(Exists(discounted))

    def filter_attr(self, queryset, name, value):
        try:
            ids = {int(v) for v in value}
        except (TypeError, ValueError):
            return queryset.none()
        groups = {}
        for av in AttributeValue.objects.filter(id__in=ids):
            groups.setdefault(av.attribute_id, set()).add(av.id)
        if not groups:          # жодного існуючого значення
            return queryset.none()
        for value_ids in groups.values():
            queryset = queryset.filter(
                Exists(Product.attribute_values.through.objects.filter(
                    product_id=OuterRef("pk"), attributevalue_id__in=value_ids)))
        return queryset