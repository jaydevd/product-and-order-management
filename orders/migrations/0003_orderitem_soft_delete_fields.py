from django.db import migrations, models

import common.models


class Migration(migrations.Migration):
    dependencies = [
        ("orders", "0002_convert_timestamps_to_unix"),
    ]

    operations = [
        migrations.AddField(
            model_name="orderitem",
            name="updated_at",
            field=models.BigIntegerField(default=common.models.get_unix_timestamp),
        ),
        migrations.AddField(
            model_name="orderitem",
            name="is_deleted",
            field=models.BooleanField(default=False),
        ),
    ]
