import json
import uuid
from decimal import Decimal

from django.db import migrations


DELETED_PRODUCT_NAME = "Deleted product"


def _table_names(schema_editor):
    return set(schema_editor.connection.introspection.table_names())


def _column_names(schema_editor, table_name):
    with schema_editor.connection.cursor() as cursor:
        description = schema_editor.connection.introspection.get_table_description(cursor, table_name)
    return {column.name for column in description}


def _normalize_uuid(value):
    if not value:
        return None
    try:
        return uuid.UUID(str(value))
    except (TypeError, ValueError, AttributeError):
        return None


def _normalize_decimal(value, fallback="0.01"):
    try:
        return Decimal(str(value))
    except Exception:
        return Decimal(fallback)


def _ensure_orderitem_schema(apps, schema_editor):
    OrderItem = apps.get_model("orders", "OrderItem")
    table_name = OrderItem._meta.db_table
    existing_tables = _table_names(schema_editor)

    if table_name not in existing_tables:
        schema_editor.create_model(OrderItem)
        return

    existing_columns = _column_names(schema_editor, table_name)
    for field_name in (
        "product_name",
        "product_description",
        "product_unit_price",
        "product_category_id",
        "product_category_name",
        "updated_at",
        "is_deleted",
    ):
        field = OrderItem._meta.get_field(field_name)
        if field.column not in existing_columns:
            schema_editor.add_field(OrderItem, field)


def _snapshot_from_product(product, fallback_price):
    if product is None:
        return {
            "product": None,
            "product_name": DELETED_PRODUCT_NAME,
            "product_description": "",
            "product_unit_price": fallback_price,
            "product_category_id": None,
            "product_category_name": "",
        }

    category = getattr(product, "category", None)
    return {
        "product": product,
        "product_name": getattr(product, "name", DELETED_PRODUCT_NAME),
        "product_description": getattr(product, "description", ""),
        "product_unit_price": getattr(product, "price", fallback_price),
        "product_category_id": getattr(category, "id", None),
        "product_category_name": getattr(category, "name", ""),
    }


def _refresh_existing_orderitems(apps):
    OrderItem = apps.get_model("orders", "OrderItem")

    for item in OrderItem._base_manager.select_related("product__category").all():
        if item.product_name and item.product_unit_price and item.product_category_name:
            continue

        snapshot = _snapshot_from_product(item.product, item.price)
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


def _backfill_from_legacy_json(apps, schema_editor):
    Order = apps.get_model("orders", "Order")
    OrderItem = apps.get_model("orders", "OrderItem")
    Product = apps.get_model("products", "Product")

    order_table = Order._meta.db_table
    if order_table not in _table_names(schema_editor):
        return

    order_columns = _column_names(schema_editor, order_table)
    if "items" not in order_columns:
        return

    product_map = {
        str(product.id): product
        for product in Product._base_manager.select_related("category").all()
    }
    existing_orders = set(OrderItem._base_manager.values_list("order_id", flat=True))

    with schema_editor.connection.cursor() as cursor:
        cursor.execute(f"SELECT id, items, created_at, updated_at FROM {order_table}")
        rows = cursor.fetchall()

    for order_id, raw_items, order_created_at, order_updated_at in rows:
        if order_id in existing_orders or not raw_items:
            continue

        if isinstance(raw_items, str):
            try:
                parsed_items = json.loads(raw_items)
            except json.JSONDecodeError:
                parsed_items = []
        else:
            parsed_items = raw_items or []

        for raw_item in parsed_items:
            if not isinstance(raw_item, dict):
                continue

            product_uuid = _normalize_uuid(raw_item.get("product_id"))
            product = product_map.get(str(product_uuid)) if product_uuid else None
            price = _normalize_decimal(raw_item.get("price"))
            snapshot = _snapshot_from_product(product, price)

            created_at = int(raw_item.get("created_at") or order_created_at)
            updated_at = int(raw_item.get("updated_at") or order_updated_at or created_at)
            quantity = int(raw_item.get("quantity") or 1)
            item_id = _normalize_uuid(raw_item.get("id")) or uuid.uuid4()

            OrderItem._base_manager.create(
                id=item_id,
                order_id=order_id,
                product_id=getattr(snapshot["product"], "id", None),
                quantity=quantity,
                price=price,
                product_name=snapshot["product_name"],
                product_description=snapshot["product_description"],
                product_unit_price=snapshot["product_unit_price"],
                product_category_id=snapshot["product_category_id"],
                product_category_name=snapshot["product_category_name"],
                created_at=created_at,
                updated_at=updated_at,
                is_deleted=False,
            )


def repair_orderitem_table(apps, schema_editor):
    _ensure_orderitem_schema(apps, schema_editor)
    _refresh_existing_orderitems(apps)
    _backfill_from_legacy_json(apps, schema_editor)


class Migration(migrations.Migration):

    dependencies = [
        ("orders", "0006_refactor_order_items_to_json"),
    ]

    operations = [
        migrations.RunPython(repair_orderitem_table, migrations.RunPython.noop),
    ]
