from .models import ProductVariant


class Cart:
    """Кошик у сесії: {"id розміру (варіанта)": кількість}."""

    SESSION_KEY = "cart_v2"   # новий ключ: старі кошики (за id товару) ігноруються

    def __init__(self, request):
        self.session = request.session
        self.cart = self.session.get(self.SESSION_KEY, {})

    def _save(self):
        self.session[self.SESSION_KEY] = self.cart

    def add(self, variant, quantity=1):
        vid = str(variant.id)
        self.cart[vid] = min(self.cart.get(vid, 0) + quantity, 99)
        self._save()

    def set(self, variant, quantity):
        if quantity <= 0:
            self.remove(variant)
            return
        self.cart[str(variant.id)] = min(quantity, 99)
        self._save()

    def remove(self, variant):
        self.cart.pop(str(variant.id), None)
        self._save()

    def clear(self):
        self.cart = {}
        self._save()

    def __iter__(self):
        variants = (ProductVariant.objects
                    .filter(id__in=self.cart.keys(), is_active=True, product__is_active=True)
                    .exclude(availability="out")
                    .select_related("product"))
        for v in variants:
            qty = self.cart[str(v.id)]
            yield {"variant": v, "product": v.product, "quantity": qty, "total": v.price * qty}

    def __len__(self):
        return sum(self.cart.values())

    def __bool__(self):
        """Кошик не порожній, лише якщо в ньому є хоча б один доступний розмір."""
        return any(True for _ in self)

    @property
    def total(self):
        return sum(item["total"] for item in self)