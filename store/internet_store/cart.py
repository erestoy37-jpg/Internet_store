from .models import Product


class Cart:
    """Кошик у сесії: {"id товару": кількість}."""

    def __init__(self, request):
        self.session = request.session
        self.cart = self.session.get("cart", {})

    def _save(self):
        self.session["cart"] = self.cart

    def add(self, product, quantity=1):
        pid = str(product.id)
        self.cart[pid] = min(self.cart.get(pid, 0) + quantity, 99)
        self._save()

    def set(self, product, quantity):
        if quantity <= 0:
            self.remove(product)
            return
        self.cart[str(product.id)] = min(quantity, 99)
        self._save()

    def remove(self, product):
        self.cart.pop(str(product.id), None)
        self._save()

    def clear(self):
        self.cart = {}
        self._save()

    def __iter__(self):
        products = Product.objects.filter(id__in=self.cart.keys(), is_active=True)
        for p in products:
            qty = self.cart[str(p.id)]
            yield {"product": p, "quantity": qty, "total": p.price * qty}

    def __len__(self):
        return sum(self.cart.values())

    @property
    def total(self):
        return sum(item["total"] for item in self)