from django.contrib.auth.models import AbstractUser
from django.db import models


class CustomUser(AbstractUser):
    """
    Application user.

    ``username`` remains the login identifier used by SimpleJWT, while email is
    required and unique for account recovery, notifications, and customer
    contact. Vendors are ordinary users with ``is_vendor=True`` and are given
    product-management permissions by the API.
    """

    email = models.EmailField(unique=True)
    phone_number = models.CharField(max_length=32, blank=True)
    address = models.TextField(blank=True)
    is_vendor = models.BooleanField(
        default=False,
        help_text="Allows this user to create and manage products through the API.",
    )

    class Meta:
        ordering = ("-date_joined",)
        verbose_name = "User"
        verbose_name_plural = "Users"

    def save(self, *args, **kwargs):
        if self.email:
            self.email = self.__class__.objects.normalize_email(self.email).lower()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.get_username()
