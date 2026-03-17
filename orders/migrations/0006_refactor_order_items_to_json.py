from decimal import Decimal
import django.core.validators
from django.db import migrations, models
import django.db.models.deletion


DELETED_PRODUCT_NAME = "Deleted product"


def _snapshot_from_product(product, fallback_price):
    if product is None:
        return {
            "product_name": DELETED_PRODUCT_NAME,
            "product_description": "",
            "product_unit_price": fallback_price,
            "product_category_id": None,
            "product_category_name": "",
        }

    category = getattr(product, "category", None)
    return {
        "product_name": product.name,
        "product_description": product.description,
        "product_unit_price": product.price,
        "product_category_id": getattr(category, "id", None),
        "product_category_name": getattr(category, "name", ""),
    }


def forwards_restore_order_items(apps, schema_editor):
    Order = apps.get_model("orders", "Order")
    OrderItem = apps.get_model("orders", "OrderItem")
    ProductCategory = apps.get_model("products", "ProductCategory")

    categories = {category.id: category for category in ProductCategory.objects.all()}

    for order in Order.objects.all():
        timeline = order.status_timeline or []
        if not timeline:
            timeline = [{"status": order.status, "timestamp": int(order.updated_at or order.created_at)}]
            order.status_timeline = timeline
            order.save(update_fields=["status_timeline"])

    for item in OrderItem.objects.all():
        product = item.product
        snapshot = _snapshot_from_product(product, item.price)
        if product and product.category_id:
            category = categories.get(product.category_id)
            if category is not None:
                snapshot["product_category_id"] = category.id
                snapshot["product_category_name"] = category.name

        item.product_name = snapshot["product_name"]
        item.product_description = snapshot["product_description"]
        item.product_unit_price = snapshot["product_unit_price"]
        item.product_category_id = snapshot["product_category_id"]
        item.product_category_name = snapshot["product_category_name"]
        item.save(
            update_fields=[
                "product_name",
                "product_description",
                "product_unit_price",
                "product_category_id",
                "product_category_name",
            ]
        )


class Migration(migrations.Migration):

    dependencies = [
        ("orders", "0005_alter_order_total_price_alter_orderitem_price"),
    ]

    operations = [
        migrations.RenameField(
            model_name="order",
            old_name="total_price",
            new_name="total_amount",
        ),
        migrations.AddField(
            model_name="order",
            name="status_timeline",
            field=models.JSONField(blank=True, default=list),
        ),
        migrations.AddField(
            model_name="orderitem",
            name="product_category_id",
            field=models.UUIDField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="orderitem",
            name="product_category_name",
            field=models.CharField(blank=True, default="", max_length=255),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="orderitem",
            name="product_description",
            field=models.TextField(blank=True, default=""),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="orderitem",
            name="product_name",
            field=models.CharField(default=DELETED_PRODUCT_NAME, max_length=255),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="orderitem",
            name="product_unit_price",
            field=models.DecimalField(
                decimal_places=2,
                default=Decimal("0.01"),
                max_digits=10,
                validators=[django.core.validators.MinValueValidator(Decimal("0.01"))],
            ),
            preserve_default=False,
        ),
        migrations.AlterField(
            model_name="orderitem",
            name="price",
            field=models.DecimalField(
                decimal_places=2,
                help_text="Price charged per unit for this order item",
                max_digits=10,
                validators=[django.core.validators.MinValueValidator(Decimal("0.01"))],
            ),
        ),
        migrations.AlterField(
            model_name="orderitem",
            name="product",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="order_items",
                to="products.product",
            ),
        ),
        migrations.AlterUniqueTogether(
            name="orderitem",
            unique_together=set(),
        ),
        migrations.RunPython(forwards_restore_order_items, migrations.RunPython.noop),
    ]
