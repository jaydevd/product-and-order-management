from django.db import migrations


def _table_names(schema_editor):
    return set(schema_editor.connection.introspection.table_names())


def _column_names(schema_editor, table_name):
    with schema_editor.connection.cursor() as cursor:
        description = schema_editor.connection.introspection.get_table_description(cursor, table_name)
    return {column.name for column in description}


def remove_legacy_order_items_column(apps, schema_editor):
    Order = apps.get_model("orders", "Order")
    table_name = Order._meta.db_table

    if table_name not in _table_names(schema_editor):
        return

    existing_columns = _column_names(schema_editor, table_name)
    if "items" not in existing_columns:
        return

    quoted_table_name = schema_editor.quote_name(table_name)
    quoted_column_name = schema_editor.quote_name("items")

    # Normalize any partially migrated rows before removing the obsolete column.
    schema_editor.execute(
        f"UPDATE {quoted_table_name} SET {quoted_column_name} = '[]' WHERE {quoted_column_name} IS NULL"
    )

    status_timeline_field = Order._meta.get_field("status_timeline")
    legacy_items_field = status_timeline_field.clone()
    legacy_items_field.set_attributes_from_name("items")
    legacy_items_field.column = "items"
    schema_editor.remove_field(Order, legacy_items_field)


class Migration(migrations.Migration):

    dependencies = [
        ("orders", "0007_restore_orderitem_table"),
    ]

    operations = [
        migrations.RunPython(remove_legacy_order_items_column, migrations.RunPython.noop),
    ]
