from django import template

from store.currency import format_kwd, format_kwd_raw

register = template.Library()
register.filter("kwd_price", format_kwd)
register.filter("kwd_raw", format_kwd_raw)
