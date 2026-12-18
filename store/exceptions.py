"""Domain exceptions for the checkout order engine.

These exceptions describe expected business outcomes rather than programming
errors. Views catch them and translate them into customer-facing Arabic
messages, while the transaction that raised them is rolled back in full.
"""


class OrderProcessingException(Exception):
    """General wrapper for an order that could not be processed transactionally."""


class InsufficientStockException(OrderProcessingException):
    """Raised when locked inventory cannot satisfy the requested quantity.

    ``product_title``, ``requested_qty`` and ``available_qty`` are carried on
    the exception so the controller can render a precise Arabic message without
    querying the database again after the transaction has rolled back.
    """

    def __init__(self, product_title, requested_qty, available_qty):
        self.product_title = product_title
        self.requested_qty = int(requested_qty)
        self.available_qty = int(available_qty)
        super().__init__(
            f"Insufficient stock for '{self.product_title}': "
            f"requested {self.requested_qty}, available {self.available_qty}."
        )


class EmptyCartException(OrderProcessingException):
    """Raised when an order creation attempt is made with an empty session cart."""

    def __init__(self, message="The session cart is empty."):
        super().__init__(message)
