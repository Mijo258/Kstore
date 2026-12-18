from django.urls import include, path
from rest_framework.routers import DefaultRouter

from store.views import (
    CategoryViewSet,
    ProductViewSet,
    checkout_view,
    order_success_view,
    simulated_payment_view,
)

app_name = "store"

router = DefaultRouter()
router.register("products", ProductViewSet, basename="product")
router.register("categories", CategoryViewSet, basename="category")

# JSON API mounted by the project URLconf at ``/api/store/``.
urlpatterns = [
    path("", include(router.urls)),
]

# Customer-facing checkout pages. ``Kstore/urls.py`` imports this list and mounts
# it at the site root so ``{% url 'checkout' %}`` resolves to ``/checkout/``.
# These names are intentionally not namespaced: the whole storefront uses the
# same flat URL names as the cart, product, and account routes.
storefront_urlpatterns = [
    path("checkout/", checkout_view, name="checkout"),
    path(
        "checkout/pay/simulate/<str:order_number>/",
        simulated_payment_view,
        name="simulated_payment",
    ),
    path(
        "checkout/success/<str:order_number>/",
        order_success_view,
        name="order_success",
    ),
]
