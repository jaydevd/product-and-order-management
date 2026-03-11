from django.db import migrations, models

import common.models


class Migration(migrations.Migration):
    dependencies = [
        ("orders", "0003_orderitem_soft_delete_fields"),
    ]

    operations = [
        migrations.AlterField(
            model_name="order",
            name="created_at",
            field=models.BigIntegerField(default=common.models.get_unix_timestamp, editable=False),
        ),
        migrations.AlterField(
            model_name="order",
            name="updated_at",
            field=models.BigIntegerField(default=common.models.get_unix_timestamp),
        ),
        migrations.AlterField(
            model_name="orderitem",
            name="created_at",
            field=models.BigIntegerField(default=common.models.get_unix_timestamp, editable=False),
        ),
        migrations.AlterField(
            model_name="orderitem",
            name="updated_at",
            field=models.BigIntegerField(default=common.models.get_unix_timestamp),
        ),
    ]
