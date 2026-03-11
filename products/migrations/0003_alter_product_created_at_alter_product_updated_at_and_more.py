from django.db import migrations, models

import common.models


class Migration(migrations.Migration):
    dependencies = [
        ("products", "0002_convert_timestamps_to_unix"),
    ]

    operations = [
        migrations.AlterField(
            model_name="product",
            name="created_at",
            field=models.BigIntegerField(default=common.models.get_unix_timestamp, editable=False),
        ),
        migrations.AlterField(
            model_name="product",
            name="updated_at",
            field=models.BigIntegerField(default=common.models.get_unix_timestamp),
        ),
        migrations.AlterField(
            model_name="productcategory",
            name="created_at",
            field=models.BigIntegerField(default=common.models.get_unix_timestamp, editable=False),
        ),
        migrations.AlterField(
            model_name="productcategory",
            name="updated_at",
            field=models.BigIntegerField(default=common.models.get_unix_timestamp),
        ),
    ]
