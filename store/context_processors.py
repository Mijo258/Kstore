"""Make the session cart available to every template."""

from store.cart import Cart


def cart(request):
    """Expose ``{{ cart }}`` globally for the header badge and mini-cart drawer."""
    return {"cart": Cart(request)}
