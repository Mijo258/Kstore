from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext


def format_kwd(value):
    """Return a KWD display amount with a dot and exactly three decimals."""
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return ""

    if not amount.is_finite():
        return ""

    with localcontext(rounding=ROUND_HALF_UP):
        return f"{amount:.3f} د.ك"


def format_kwd_raw(value):
    """Return a plain ``12.500`` string, free of locale formatting.

    Used for machine-readable values such as ``data-*`` attributes, where the
    Arabic locale would otherwise substitute a comma decimal separator.
    """
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return ""

    if not amount.is_finite():
        return ""

    with localcontext(rounding=ROUND_HALF_UP):
        return f"{amount:.3f}"
