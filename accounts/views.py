from django.contrib.auth import get_user_model, login
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.urls import reverse_lazy
from django.utils.decorators import method_decorator
from django.views.decorators.debug import sensitive_post_parameters
from django.views.generic import FormView
from rest_framework import generics, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from accounts.forms import StorefrontRegistrationForm
from accounts.serializers import (
    CustomTokenObtainPairSerializer,
    UserProfileSerializer,
    UserRegistrationSerializer,
)


@method_decorator(sensitive_post_parameters("password1", "password2"), name="dispatch")
class StorefrontRegisterView(FormView):
    template_name = "storefront_auth.html"
    form_class = StorefrontRegistrationForm
    success_url = reverse_lazy("home")
    extra_context = {"auth_title": "إنشاء حساب", "is_registration": True}

    def form_valid(self, form):
        try:
            with transaction.atomic():
                user = form.save()
        except IntegrityError:
            duplicate = get_user_model().objects.filter(
                Q(username__iexact=form.cleaned_data["username"])
                | Q(email__iexact=form.cleaned_data["email"])
            ).exists()
            if not duplicate:
                raise
            form.add_error(None, "اسم المستخدم أو البريد الإلكتروني مستخدم بالفعل.")
            return self.form_invalid(form)
        login(self.request, user)
        return super().form_valid(form)


class RegisterAPIView(generics.CreateAPIView):
    serializer_class = UserRegistrationSerializer
    permission_classes = [AllowAny]
    authentication_classes = []

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        profile = UserProfileSerializer(user, context={"request": request})
        return Response(profile.data, status=status.HTTP_201_CREATED)


class UserProfileAPIView(generics.RetrieveUpdateAPIView):
    serializer_class = UserProfileSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "put", "patch", "head", "options"]

    def get_object(self):
        return self.request.user


class LoginAPIView(TokenObtainPairView):
    serializer_class = CustomTokenObtainPairSerializer
    permission_classes = [AllowAny]
    authentication_classes = []


class RefreshTokenAPIView(TokenRefreshView):
    permission_classes = [AllowAny]
    authentication_classes = []
