from django.urls import path

from accounts.views import (
    LoginAPIView,
    RefreshTokenAPIView,
    RegisterAPIView,
    UserProfileAPIView,
)

app_name = "accounts"

urlpatterns = [
    path("register/", RegisterAPIView.as_view(), name="register"),
    path("login/", LoginAPIView.as_view(), name="login"),
    path("token/refresh/", RefreshTokenAPIView.as_view(), name="token-refresh"),
    path("profile/", UserProfileAPIView.as_view(), name="profile"),
]
