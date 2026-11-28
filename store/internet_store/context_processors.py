from .cart import Cart
from .models import Category


def common(request):
    cart = Cart(request)
    items = list(cart)
    return {
        "cart_count": sum(i["quantity"] for i in items),
        "cart_items": items,
        "cart_total": sum(i["total"] for i in items),
        "nav_categories": Category.objects.all(),
    }