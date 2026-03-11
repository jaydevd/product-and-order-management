# Generated migration to convert DateTimeField to BigIntegerField (Unix timestamps)

from django.db import migrations, models
from django.utils import timezone
import orders.models


def convert_datetime_to_unix(apps, schema_editor):
    """Convert existing datetime values to Unix timestamps."""
    Order = apps.get_model('orders', 'Order')
    OrderItem = apps.get_model('orders', 'OrderItem')
    
    # Convert Order timestamps
    for order in Order.objects.all():
        if order.created_at:
            # Only convert if it's a datetime object, not already an int
            if hasattr(order.created_at, 'timestamp'):
                order.created_at = int(order.created_at.timestamp())
        if order.updated_at:
            if hasattr(order.updated_at, 'timestamp'):
                order.updated_at = int(order.updated_at.timestamp())
        order.save(update_fields=['created_at', 'updated_at'])
    
    # Convert OrderItem timestamps
    for item in OrderItem.objects.all():
        if item.created_at:
            if hasattr(item.created_at, 'timestamp'):
                item.created_at = int(item.created_at.timestamp())
        item.save(update_fields=['created_at'])


def reverse_convert(apps, schema_editor):
    """Reverse conversion (not implemented for safety)."""
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('orders', '0001_initial'),
    ]

    operations = [
        migrations.RemoveField(
            model_name='order',
            name='created_at',
        ),
        migrations.RemoveField(
            model_name='order',
            name='updated_at',
        ),
        migrations.RemoveField(
            model_name='orderitem',
            name='created_at',
        ),
        migrations.AddField(
            model_name='order',
            name='created_at',
            field=models.BigIntegerField(default=orders.models.get_current_timestamp),
        ),
        migrations.AddField(
            model_name='order',
            name='updated_at',
            field=models.BigIntegerField(default=orders.models.get_current_timestamp),
        ),
        migrations.AddField(
            model_name='orderitem',
            name='created_at',
            field=models.BigIntegerField(default=orders.models.get_current_timestamp),
        ),
        migrations.RunPython(convert_datetime_to_unix, reverse_convert),
    ]
