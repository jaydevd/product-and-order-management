from django.db import migrations, models

import common.models


class Migration(migrations.Migration):
    dependencies = [
        ("user", "0005_convert_timestamps_to_unix"),
    ]

    operations = [
        migrations.AlterField(
            model_name="user",
            name="created_at",
            field=models.BigIntegerField(default=common.models.get_unix_timestamp, editable=False),
        ),
        migrations.AlterField(
            model_name="user",
            name="updated_at",
            field=models.BigIntegerField(default=common.models.get_unix_timestamp),
        ),
    ]
