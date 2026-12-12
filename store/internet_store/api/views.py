from decimal import Decimal

from django.db.models import Min, Q
from django.middleware.csrf import get_token
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, mixins, status, viewsets
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.generics import get_object_or_404
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from ..cart import Cart
from ..models import Attribute, Brand, Category, Order, Product, ProductVariant
from ..services import EmptyCartError, create_order_from_cart
from .authentication import CsrfSessionAuthentication
from .filters import ProductFilter
from .serializers import (AttributeSerializer, BrandSerializer, CartAddSerializer,
                          CartSerializer, CartSetSerializer, CategorySerializer,
                          OrderSerializer, ProductDetailSerializer,
                          ProductListSerializer)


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


# --- CSRF-токен для JS-клієнтів ------------------------------------------------

@method_decorator(ensure_csrf_cookie, name="dispatch")
class CsrfView(APIView):
    """GET /api/v1/csrf/ - віддає токен і ставить cookie csrftoken.
    Токен потрібно передавати в заголовку X-CSRFToken у POST/PATCH/DELETE."""
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"csrfToken": get_token(request._request)})


# --- Кошик (зберігається в сесії, як і на сайті) ---------------------------------

class CartBaseView(APIView):
    authentication_classes = [CsrfSessionAuthentication]
    permission_classes = [AllowAny]

    def cart_response(self, request, status_code=status.HTTP_200_OK):
        items = list(Cart(request))
        data = CartSerializer({
            "items": items,
            "count": sum(i["quantity"] for i in items),
            "total": sum((i["total"] for i in items), Decimal("0")),
        }, context={"request": request}).data
        return Response(data, status=status_code)


class CartView(CartBaseView):
    """GET - вміст кошика, DELETE - очистити кошик."""

    def get(self, request):
        return self.cart_response(request)

    def delete(self, request):
        Cart(request).clear()
        return self.cart_response(request)


class CartItemsView(CartBaseView):
    """POST {variant_id, quantity} - додати розмір у кошик."""

    def post(self, request):
        serializer = CartAddSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        Cart(request).add(serializer.validated_data["variant"],
                          serializer.validated_data["quantity"])
        return self.cart_response(request, status.HTTP_201_CREATED)


class CartItemDetailView(CartBaseView):
    """PATCH {quantity} - змінити кількість (0 = видалити), DELETE - прибрати з кошика."""

    def _get_variant_in_cart(self, request, variant_id):
        cart = Cart(request)
        if str(variant_id) not in cart.cart:
            raise NotFound("Цього розміру немає в кошику.")
        return cart, get_object_or_404(ProductVariant, pk=variant_id)

    def patch(self, request, variant_id):
        serializer = CartSetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        cart, variant = self._get_variant_in_cart(request, variant_id)
        cart.set(variant, serializer.validated_data["quantity"])
        return self.cart_response(request)

    def delete(self, request, variant_id):
        cart, variant = self._get_variant_in_cart(request, variant_id)
        cart.remove(variant)
        return self.cart_response(request)


# --- Замовлення ------------------------------------------------------------------

class OrderViewSet(mixins.CreateModelMixin, mixins.ListModelMixin,
                   mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """POST - оформити замовлення з кошика (може й гість).
    GET (список і деталі) - лише для авторизованих, і тільки свої замовлення."""
    serializer_class = OrderSerializer
    authentication_classes = [CsrfSessionAuthentication]

    def get_permissions(self):
        return [AllowAny() if self.action == "create" else IsAuthenticated()]

    def get_throttles(self):
        if self.action == "create":
            self.throttle_scope = "orders"       # ліміт з REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]
            return [ScopedRateThrottle()]
        return super().get_throttles()

    def get_queryset(self):
        return (Order.objects.filter(user=self.request.user)
                .prefetch_related("items__product"))

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            order = create_order_from_cart(
                Cart(request), Order(**serializer.validated_data), request.user)
        except EmptyCartError:
            raise ValidationError({"cart": "Кошик порожній або товари недоступні."})
        request.session["last_order"] = order.pk
        return Response(self.get_serializer(order).data, status=status.HTTP_201_CREATED)