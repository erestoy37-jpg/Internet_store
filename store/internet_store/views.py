from urllib.parse import urlsplit

from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme

from django.contrib.auth import login
from django.db.models import Exists, F, Min, OuterRef, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .cart import Cart
from .forms import OrderForm, RegisterForm
from .models import Category, Order, Product, ProductVariant
from .services import EmptyCartError, create_order_from_cart
from .selectors import apply_selection, build_chips, build_facets, parse_selection

SORTS = {"new": "-created_at", "price": "sort_price", "-price": "-sort_price"}

PAGES = {
    "delivery": ("Доставка та оплата", [
        "Відправляємо замовлення Новою поштою, Укрпоштою та кур’єром по всій Україні.",
        "Оплата: карткою онлайн або при отриманні. Замініть цей текст власними умовами.",
    ]),
    "returns": ("Повернення та обмін", [
        "Ви можете повернути або обміняти товар протягом 14 днів з моменту отримання.",
        "Замініть цей текст власними умовами повернення.",
    ]),
    "about": ("Про нас", [
        "Тихий Сон — текстиль для дому від виробника: ковдри, подушки, постільна білизна.",
        "Розкажіть тут про виробництво, команду та цінності магазину.",
    ]),
    "contacts": ("Контакти", [
        "Безкоштовна лінія: 0 (800) 000 000. Щодня 9:00–18:00.",
        "Київ, вул. Прикладна, 1. Замініть на свої дані.",
    ]),
}


def _int(value, default=1):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default

def _back_to_page(request):
    """Повертає на сторінку, з якої прийшов користувач, і відкриває панель кошика."""
    ref = request.META.get("HTTP_REFERER", "")
    if ref and url_has_allowed_host_and_scheme(ref, allowed_hosts={request.get_host()}):
        if urlsplit(ref).path != reverse("cart"):
            return redirect(ref.split("#")[0] + "#cart")
    return redirect("cart")

def index(request):
    active_cat = request.GET.get("cat", "")
    hits = (Product.objects.filter(is_active=True, is_hit=True)
            .select_related("category", "brand").prefetch_related("variants"))
    if active_cat:
        hits = hits.filter(category__slug=active_cat)
    return render(request, "index.html", {
        "categories": Category.objects.all(),
        "hits": hits[:8],
        "active_cat": active_cat,
    })


def catalog(request, slug=None):
    products = (Product.objects.filter(is_active=True)
                .select_related("category", "brand").prefetch_related("variants")
                # sort_price - найменша ціна серед активних розмірів (для сортування й фільтра ціни);
                # товари без активних розмірів у каталозі не показуємо
                .annotate(sort_price=Min("variants__price", filter=Q(variants__is_active=True)))
                .filter(sort_price__isnull=False))
    category = None
    title = "Каталог"
    if slug:
        category = get_object_or_404(Category, slug=slug)
        products = products.filter(category=category)
        title = category.name

    q = request.GET.get("q", "").strip()
    if q:
        products = products.filter(Q(name__icontains=q) | Q(description__icontains=q))
        title = f"Пошук: {q}"

    sale = request.GET.get("sale") == "1"
    if sale:
        discounted = ProductVariant.objects.filter(
            product=OuterRef("pk"), is_active=True, old_price__gt=F("price"))
        products = products.filter(Exists(discounted))
        if not q and not slug:
            title = "Розпродаж"

    # фільтри панелі: виробник, ціна, характеристики (+ лічильники біля значень)
    selection = parse_selection(request.GET)
    facets = build_facets(products, selection)
    chips, reset_url = build_chips(request.path, request.GET, facets, selection)
    products = apply_selection(products, selection)

    sort = request.GET.get("sort", "new")
    products = products.order_by(SORTS.get(sort, "-created_at"))

    return render(request, "catalog.html", {
        "category": category, "products": products, "title": title,
        "q": q, "sale": sale, "sort": sort,
        "facets": facets, "selection": selection, "chips": chips, "reset_url": reset_url,
    })


def product_detail(request, slug):
    product = get_object_or_404(
        Product.objects.select_related("category", "brand")
        .prefetch_related("images", "variants", "attribute_values__attribute"),
        slug=slug, is_active=True)
    related = (Product.objects.filter(category=product.category, is_active=True)
               .exclude(pk=product.pk).select_related("category", "brand")
               .prefetch_related("variants")[:4])
    return render(request, "product_detail.html", {"product": product, "related": related})


def cart_detail(request):
    return render(request, "cart.html", {"cart": Cart(request)})


@require_POST
def cart_add(request):
    variant = get_object_or_404(
        ProductVariant, id=_int(request.POST.get("variant_id"), 0),
        is_active=True, product__is_active=True)
    if variant.can_buy:
        Cart(request).add(variant, max(_int(request.POST.get("quantity")), 1))
    return _back_to_page(request)


@require_POST
def cart_update(request, variant_id):
    variant = get_object_or_404(ProductVariant, id=variant_id)
    Cart(request).set(variant, _int(request.POST.get("quantity")))
    return _back_to_page(request)


@require_POST
def cart_remove(request, variant_id):
    variant = get_object_or_404(ProductVariant, id=variant_id)
    Cart(request).remove(variant)
    return _back_to_page(request)


def checkout(request):
    cart = Cart(request)
    if not cart:
        return redirect("cart")

    if request.method == "POST":
        form = OrderForm(request.POST)
        if form.is_valid():
            try:
                order = create_order_from_cart(cart, form.save(commit=False), request.user)
            except EmptyCartError:
                return redirect("cart")
            request.session["last_order"] = order.pk
            return redirect("order_success", pk=order.pk)
    else:
        initial = {"email": request.user.email} if request.user.is_authenticated else None
        form = OrderForm(initial=initial)

    return render(request, "checkout.html", {"cart": cart, "form": form})


def order_success(request, pk):
    if request.session.get("last_order") != pk:
        return redirect("index")
    order = get_object_or_404(Order, pk=pk)
    return render(request, "order_success.html", {"order": order})


def register(request):
    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            login(request, form.save())
            return redirect("index")
    else:
        form = RegisterForm()
    return render(request, "register.html", {"form": form})


def info_page(request, slug):
    if slug not in PAGES:
        raise Http404
    title, paragraphs = PAGES[slug]
    return render(request, "page.html", {"title": title, "paragraphs": paragraphs})