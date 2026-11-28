from django.db import migrations


def create_default_variants(apps, schema_editor):
    """Кожному наявному товару без розмірів створюємо розмір «Стандарт» з його поточною ціною."""
    Product = apps.get_model("internet_store", "Product")
    ProductVariant = apps.get_model("internet_store", "ProductVariant")
    for product in Product.objects.filter(variants__isnull=True):
        ProductVariant.objects.create(
            product=product,
            size="Стандарт",
            price=product.price,
            old_price=product.old_price,
        )


class Migration(migrations.Migration):

    dependencies = [
        ("internet_store", "0003_brand_variant"),
    ]

    operations = [
        # Зворотна дія порожня: при відкоті варіанти просто видалить 0003.
        migrations.RunPython(create_default_variants, migrations.RunPython.noop),
    ]