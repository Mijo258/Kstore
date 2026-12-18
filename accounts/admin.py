from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin

from accounts.forms import CustomUserChangeForm, CustomUserCreationForm

User = get_user_model()

ADD_USER_FIELDS = ["username"]
if "usable_password" in CustomUserCreationForm.base_fields:
    ADD_USER_FIELDS.append("usable_password")
ADD_USER_FIELDS.extend(
    [
        "email",
        "first_name",
        "last_name",
        "phone_number",
        "address",
        "is_vendor",
        "password1",
        "password2",
    ]
)


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    model = User
    form = CustomUserChangeForm
    add_form = CustomUserCreationForm
    list_display = (
        "username",
        "email",
        "first_name",
        "last_name",
        "is_vendor",
        "is_staff",
        "is_active",
        "date_joined",
    )
    list_filter = ("is_vendor", "is_staff", "is_superuser", "is_active", "groups")
    search_fields = ("username", "email", "first_name", "last_name", "phone_number")
    ordering = ("-date_joined",)
    list_editable = ("is_vendor",)
    readonly_fields = ("date_joined", "last_login")

    fieldsets = UserAdmin.fieldsets + (
        (
            "Marketplace profile",
            {"fields": ("phone_number", "address", "is_vendor")},
        ),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": tuple(ADD_USER_FIELDS),
            },
        ),
    )
