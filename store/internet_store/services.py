"""Бізнес-логіка, спільна для сайту й API (щоб правила не дублювались)."""
from django.db import transaction

from .models import OrderItem


class EmptyCartError(Exception):
    """У кошику немає жодного доступного товару."""


def create_order_from_cart(cart, order, user=None):
    """Зберігає замовлення (`order` - ще не збережений Order) з поточного кошика.

    Ціна й розмір записуються в рядки замовлення «знімком», кошик після цього очищується.
    Або створюється все замовлення, або нічого (transaction.atomic).
    """
    items = list(cart)
    if not items:
        raise EmptyCartError
    with transaction.atomic():
        if user is not None and user.is_authenticated:
            order.user = user
        order.save()
        for item in items:
            variant = item["variant"]
            OrderItem.objects.create(
                order=order, product=item["product"], variant=variant,
                size=variant.size, price=variant.price, quantity=item["quantity"])
    cart.clear()
    return order