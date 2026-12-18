from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AdminUserCreationForm, UserChangeForm, UserCreationForm

User = get_user_model()


class StorefrontRegistrationForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email")
        labels = {"email": "البريد الإلكتروني"}

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("البريد الإلكتروني مستخدم بالفعل.", code="unique")
        return email


class CustomUserCreationForm(AdminUserCreationForm):
    """Admin creation form that exposes the marketplace profile fields."""

    class Meta(AdminUserCreationForm.Meta):
        model = User
        fields = (
            "username",
            "email",
            "first_name",
            "last_name",
            "phone_number",
            "address",
            "is_vendor",
        )


class CustomUserChangeForm(UserChangeForm):
    """Admin edit form bound to the project's swapped user model."""

    class Meta(UserChangeForm.Meta):
        model = User
        fields = "__all__"
