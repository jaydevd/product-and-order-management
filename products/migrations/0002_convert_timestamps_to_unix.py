# Generated migration to convert DateTimeField to BigIntegerField (Unix timestamps)

from django.db import migrations, models
from django.utils import timezone
import products.models


def convert_datetime_to_unix(apps, schema_editor):
    """Convert existing datetime values to Unix timestamps."""
    ProductCategory = apps.get_model('products', 'ProductCategory')
    Product = apps.get_model('products', 'Product')
    
    # Convert ProductCategory timestamps
    for category in ProductCategory.objects.all():
        if category.created_at:
            # Only convert if it's a datetime object, not already an int
            if hasattr(category.created_at, 'timestamp'):
                category.created_at = int(category.created_at.timestamp())
        if category.updated_at:
            if hasattr(category.updated_at, 'timestamp'):
                category.updated_at = int(category.updated_at.timestamp())
        category.save(update_fields=['created_at', 'updated_at'])
    
    # Convert Product timestamps
    for product in Product.objects.all():
        if product.created_at:
            if hasattr(product.created_at, 'timestamp'):
                product.created_at = int(product.created_at.timestamp())
        if product.updated_at:
            if hasattr(product.updated_at, 'timestamp'):
                product.updated_at = int(product.updated_at.timestamp())
        product.save(update_fields=['created_at', 'updated_at'])


def reverse_convert(apps, schema_editor):
    """Reverse conversion (not implemented for safety)."""
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('products', '0001_initial'),
    ]

    operations = [
        migrations.RemoveField(
            model_name='productcategory',
            name='created_at',
        ),
        migrations.RemoveField(
            model_name='productcategory',
            name='updated_at',
        ),
        migrations.RemoveField(
            model_name='product',
            name='created_at',
        ),
        migrations.RemoveField(
            model_name='product',
            name='updated_at',
        ),
        migrations.AddField(
            model_name='productcategory',
            name='created_at',
            field=models.BigIntegerField(default=products.models.get_current_timestamp),
        ),
        migrations.AddField(
            model_name='productcategory',
            name='updated_at',
            field=models.BigIntegerField(default=products.models.get_current_timestamp),
        ),
        migrations.AddField(
            model_name='product',
            name='created_at',
            field=models.BigIntegerField(default=products.models.get_current_timestamp),
        ),
        migrations.AddField(
            model_name='product',
            name='updated_at',
            field=models.BigIntegerField(default=products.models.get_current_timestamp),
        ),
        migrations.RunPython(convert_datetime_to_unix, reverse_convert),
    ]
