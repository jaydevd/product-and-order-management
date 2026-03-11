# Generated migration to convert DateTimeField/nullable BigIntegerField to proper BigIntegerField with defaults

from django.db import migrations, models
from django.utils import timezone
import user.models


def set_default_timestamps(apps, schema_editor):
    """Set default timestamps for existing users."""
    User = apps.get_model('user', 'User')
    current_timestamp = int(timezone.now().timestamp())
    
    for user in User.objects.all():
        # Handle cases where created_at/updated_at might be None or datetime
        if not user.created_at or (hasattr(user.created_at, 'timestamp') and user.created_at):
            if hasattr(user.created_at, 'timestamp'):
                user.created_at = int(user.created_at.timestamp())
            elif not user.created_at:
                user.created_at = current_timestamp
        
        if not user.updated_at or (hasattr(user.updated_at, 'timestamp') and user.updated_at):
            if hasattr(user.updated_at, 'timestamp'):
                user.updated_at = int(user.updated_at.timestamp())
            elif not user.updated_at:
                user.updated_at = current_timestamp
        
        user.save(update_fields=['created_at', 'updated_at'])


def reverse_convert(apps, schema_editor):
    """Reverse conversion (not implemented for safety)."""
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('user', '0004_user_role'),
    ]

    operations = [
        migrations.AlterField(
            model_name='user',
            name='created_at',
            field=models.BigIntegerField(default=user.models.get_current_timestamp),
        ),
        migrations.AlterField(
            model_name='user',
            name='updated_at',
            field=models.BigIntegerField(default=user.models.get_current_timestamp),
        ),
        migrations.RunPython(set_default_timestamps, reverse_convert),
    ]
