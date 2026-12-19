"""Фільтри каталогу: розбір параметрів, застосування й підрахунок лічильників.

Спільна логіка для сайту (панель фільтрів) і API. Правила:
  * значення однієї характеристики поєднуються через АБО, різні характеристики - через І;
  * лічильник біля значення показує, скільки товарів буде, якщо його вибрати
    при поточних інших фільтрах (власна група фільтра при підрахунку не враховується).
"""
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from django.db.models import Count, Exists, OuterRef, Q

from .models import Attribute, AttributeValue, Brand, Product

MAX_PRICE = Decimal("99999999")        # більше за це поле ціни в базі не вміщає


# --- Розбір параметрів --------------------------------------------------------------

def parse_ints(values):
    """Список рядків -> множина цілих; сміття ("abc", "") мовчки ігнорується."""
    result = set()
    for v in values:
        try:
            n = int(v)
        except (TypeError, ValueError):
            continue
        if 0 < n < 2 ** 31:
            result.add(n)
    return result


def parse_price(value):
    """'1500' -> Decimal; порожнє, від'ємне, NaN, Infinity, надто велике -> None."""
    if value in (None, ""):
        return None
    try:
        d = Decimal(str(value).strip().replace(",", "."))
    except (InvalidOperation, ValueError):
        return None
    if not d.is_finite() or d < 0 or d > MAX_PRICE:
        return None
    return d


def group_value_ids(value_ids):
    """{id значень} -> {id характеристики: {id значень}} (лише наявні в базі значення)."""
    groups = defaultdict(set)
    rows = AttributeValue.objects.filter(id__in=value_ids).values_list("attribute_id", "id")
    for attribute_id, value_id in rows:
        groups[attribute_id].add(value_id)
    return dict(groups)


@dataclass
class Selection:
    brands: set = field(default_factory=set)       # slug виробників
    attrs: dict = field(default_factory=dict)      # {id характеристики: {id значень}}
    price_min: Decimal = None
    price_max: Decimal = None

    @property
    def active(self):
        return bool(self.brands or self.attrs or self.price_min is not None
                    or self.price_max is not None)


def parse_selection(params):
    """params - QueryDict (request.GET): brand=slug&brand=slug, f=<id значення>, price_min, price_max."""
    selection = Selection(
        brands={b.strip() for b in params.getlist("brand") if b.strip()},
        attrs=group_value_ids(parse_ints(params.getlist("f"))),
        price_min=parse_price(params.get("price_min")),
        price_max=parse_price(params.get("price_max")),
    )
    if (selection.price_min is not None and selection.price_max is not None
            and selection.price_min > selection.price_max):
        selection.price_min, selection.price_max = selection.price_max, selection.price_min
    return selection


# --- Застосування -------------------------------------------------------------------

def filter_by_value_ids(queryset, value_ids):
    """Товари, що мають вибрані значення: АБО в межах характеристики, І між характеристиками."""
    for ids in value_ids:
        queryset = queryset.filter(Exists(
            Product.attribute_values.through.objects.filter(
                product_id=OuterRef("pk"), attributevalue_id__in=ids)))
    return queryset


def _apply(queryset, selection, skip_brand=False, skip_attr=None, skip_price=False):
    if selection.brands and not skip_brand:
        queryset = queryset.filter(brand__slug__in=selection.brands)
    queryset = filter_by_value_ids(
        queryset, [ids for attr_id, ids in selection.attrs.items() if attr_id != skip_attr])
    if not skip_price:
        if selection.price_min is not None:
            queryset = queryset.filter(sort_price__gte=selection.price_min)
        if selection.price_max is not None:
            queryset = queryset.filter(sort_price__lte=selection.price_max)
    return queryset


def apply_selection(queryset, selection):
    """queryset має бути з анотацією sort_price (найменша ціна серед активних розмірів)."""
    return _apply(queryset, selection)


# --- Лічильники ---------------------------------------------------------------------

def build_facets(base, selection):
    """Дані для панелі фільтрів.

    base - товари після категорії/пошуку/розпродажу, але ще БЕЗ вибраних фільтрів.
    """
    # виробники
    ids = list(_apply(base, selection, skip_brand=True).values_list("pk", flat=True))
    brands = []
    for brand in (Brand.objects
                  .annotate(n=Count("products", filter=Q(products__pk__in=ids)))
                  .order_by("name")):
        checked = brand.slug in selection.brands
        if brand.n or checked:
            brands.append({"obj": brand, "count": brand.n, "checked": checked})

    # характеристики
    attributes = []
    for attribute in Attribute.objects.filter(use_in_filter=True):
        ids = list(_apply(base, selection, skip_attr=attribute.id).values_list("pk", flat=True))
        chosen = selection.attrs.get(attribute.id, set())
        values = []
        for value in (AttributeValue.objects.filter(attribute=attribute)
                      .annotate(n=Count("products", filter=Q(products__pk__in=ids)))):
            checked = value.id in chosen
            if value.n or checked:
                values.append({"obj": value, "count": value.n, "checked": checked})
        if values:
            attributes.append({"attribute": attribute, "values": values})

    # межі цін (за поточними іншими фільтрами)
    prices = [p for _, p in _apply(base, selection, skip_price=True).values_list("pk", "sort_price")]
    price = {"min": min(prices), "max": max(prices)} if prices else {"min": None, "max": None}

    return {"brands": brands, "attributes": attributes, "price": price}


# --- Вибрані фільтри (чіпси) --------------------------------------------------------

def _url(path, params):
    qs = params.urlencode()
    return f"{path}?{qs}" if qs else path


def build_chips(path, params, facets, selection):
    """[(підпис, адреса без цього фільтра)] + адреса повного скидання."""
    chips = []

    def without(key, value=None):
        p = params.copy()
        if value is None:
            p.pop(key, None)
        else:
            p.setlist(key, [v for v in p.getlist(key) if v != str(value)])
        return _url(path, p)

    for b in facets["brands"]:
        if b["checked"]:
            chips.append((b["obj"].name, without("brand", b["obj"].slug)))
    for group in facets["attributes"]:
        for v in group["values"]:
            if v["checked"]:
                chips.append((f'{group["attribute"].name}: {v["obj"].value}', without("f", v["obj"].id)))
    if selection.price_min is not None or selection.price_max is not None:
        lo = f"від {selection.price_min:.0f}" if selection.price_min is not None else ""
        hi = f"до {selection.price_max:.0f}" if selection.price_max is not None else ""
        p = params.copy()
        p.pop("price_min", None)
        p.pop("price_max", None)
        chips.append((f"Ціна {lo} {hi}".replace("  ", " ").strip() + " ₴", _url(path, p)))

    reset = params.copy()
    for key in ("brand", "f", "price_min", "price_max"):
        reset.pop(key, None)
    return chips, _url(path, reset)