from django.db import migrations


def create_missing_variants(apps, schema_editor):
    """Товари, додані після 0004 лише з ціною, теж отримують розмір «Стандарт»."""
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
        ("internet_store", "0005_orderitem_variant"),
    ]

    operations = [
        migrations.RunPython(create_missing_variants, migrations.RunPython.noop),
        migrations.RemoveField(model_name="product", name="price"),
        migrations.RemoveField(model_name="product", name="old_price"),
    ]