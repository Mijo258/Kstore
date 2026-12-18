from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth.views import LoginView, LogoutView
from django.urls import include, path, reverse_lazy
from django.views.generic import TemplateView

from accounts.views import StorefrontRegisterView
from store.urls import storefront_urlpatterns
from store.views import (
    cart_add_view,
    cart_detail_view,
    cart_remove_view,
    cart_update_view,
    home_view,
    product_detail_view,
    product_list_view,
    test_media,
)

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/accounts/", include("accounts.urls")),
    path("api/store/", include("store.urls")),
    path(
        "sign-in/",
        LoginView.as_view(
            template_name="storefront_auth.html",
            next_page=reverse_lazy("home"),
            extra_context={"auth_title": "تسجيل الدخول"},
        ),
        name="storefront_sign_in",
    ),
    path("register/", StorefrontRegisterView.as_view(), name="storefront_register"),
    path("sign-out/", LogoutView.as_view(next_page=reverse_lazy("home")), name="storefront_sign_out"),
    path("", home_view, name="home"),
    path("products/", product_list_view, name="product_list"),
    path("products/<slug:slug>/", product_detail_view, name="product_detail"),
    path("cart/", cart_detail_view, name="cart_detail"),
    path("cart/add/<int:product_id>/", cart_add_view, name="cart_add"),
    path("cart/remove/<str:item_key>/", cart_remove_view, name="cart_remove"),
    path("cart/update/<str:item_key>/", cart_update_view, name="cart_update"),
]

# Checkout routes live in ``store/urls.py`` next to the store app's API router.
urlpatterns += storefront_urlpatterns

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += [
        path(
            f"{settings.TEST_MEDIA_URL.lstrip('/')}<str:filename>",
            test_media,
            name="test_media",
        ),
        path(
            "api-lab/",
            TemplateView.as_view(template_name="api_lab.html"),
            name="api_lab",
        ),
    ]
