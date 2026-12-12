from django.urls import path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("products", views.ProductViewSet, basename="product")
router.register("categories", views.CategoryViewSet, basename="category")
router.register("brands", views.BrandViewSet, basename="brand")
router.register("attributes", views.AttributeViewSet, basename="attribute")
router.register("orders", views.OrderViewSet, basename="order")

urlpatterns = [
    path("csrf/", views.CsrfView.as_view(), name="api-csrf"),
    path("cart/", views.CartView.as_view(), name="api-cart"),
    path("cart/items/", views.CartItemsView.as_view(), name="api-cart-items"),
    path("cart/items/<int:variant_id>/", views.CartItemDetailView.as_view(), name="api-cart-item"),
] + router.urls