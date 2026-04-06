import uuid
from django.db import models
from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin, BaseUserManager
from common.models import TimeStampedSoftDeleteModel, get_unix_timestamp
from user.validators import INDIA_COUNTRY_CODE, phone_number_validator, pincode_validator


def get_current_timestamp():
    """Backward-compatible helper used by historical migrations."""
    return get_unix_timestamp()



class UserManager(BaseUserManager):
    def get_queryset(self):
        return super().get_queryset().filter(is_deleted=False)

    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("Email is required")

        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)   # ✅ important
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("role", Role.ADMIN)

        return self.create_user(email, password, **extra_fields)


class Role(models.TextChoices):
    ADMIN = "admin", "Admin"
    MANAGER = "manager", "Manager"
    USER = "user", "User"


class User(AbstractBaseUser, PermissionsMixin, TimeStampedSoftDeleteModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    email = models.EmailField(unique=True)
    first_name = models.CharField(max_length=255)
    last_name = models.CharField(max_length=255)
    primary_phone_number = models.CharField(max_length=10, blank=True, default="", validators=[phone_number_validator])
    alternate_phone_number = models.CharField(max_length=10, blank=True, default="", validators=[phone_number_validator])
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.USER)

    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = []

    objects = UserManager()

    def __str__(self):
        return self.email


class StateMaster(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=8, unique=True)
    name = models.CharField(max_length=100, unique=True)

    class Meta:
        ordering = ("name",)

    def __str__(self):
        return self.name


class CityMaster(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    state = models.ForeignKey(StateMaster, on_delete=models.CASCADE, related_name="cities")
    name = models.CharField(max_length=100)

    class Meta:
        ordering = ("name",)
        constraints = [
            models.UniqueConstraint(fields=("state", "name"), name="unique_city_per_state"),
        ]

    def __str__(self):
        return f"{self.name}, {self.state.name}"


class PincodeMaster(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    city = models.ForeignKey(CityMaster, on_delete=models.CASCADE, related_name="pincodes")
    code = models.CharField(max_length=6, validators=[pincode_validator])

    class Meta:
        ordering = ("code",)
        constraints = [
            models.UniqueConstraint(fields=("city", "code"), name="unique_pincode_per_city"),
        ]

    def __str__(self):
        return self.code


class UserAddress(TimeStampedSoftDeleteModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="addresses")
    label = models.CharField(max_length=50, blank=True, default="")
    recipient_name = models.CharField(max_length=255, blank=True, default="")
    block_number = models.CharField(max_length=100)
    house_name = models.CharField(max_length=255)
    street_area = models.CharField(max_length=255)
    landmark = models.CharField(max_length=255, blank=True, default="")
    state = models.ForeignKey(StateMaster, on_delete=models.PROTECT, related_name="addresses")
    city = models.ForeignKey(CityMaster, on_delete=models.PROTECT, related_name="addresses")
    pincode = models.ForeignKey(PincodeMaster, on_delete=models.PROTECT, related_name="addresses")

    class Meta:
        ordering = ("-updated_at", "-created_at")

    @property
    def country_code(self):
        return INDIA_COUNTRY_CODE

    def __str__(self):
        return f"{self.user.email} - {self.city.name} {self.pincode.code}"
