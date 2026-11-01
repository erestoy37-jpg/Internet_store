from .cart import Cart
from .models import Category


def common(request):
    return {
        "cart_count": len(Cart(request)),
        "nav_categories": Category.objects.all(),
    }