"""Customer-facing checkout forms for the Warba wood workshop storefront."""

import re

from django import forms

from store.models import Order

# Kuwaiti numbers are eight digits. Mobile lines start with 5, 6 or 9, landlines
# with 2. The country code is optional and may be written as +965, 00965 or 965.
KUWAIT_PHONE_PATTERN = re.compile(r"^(?:(?:\+|00)?965)?([2569]\d{7})$")

INPUT_CLASSES = (
    "w-full rounded-xl border border-[#c68a4c]/25 bg-[#140d08] px-4 py-3 "
    "text-[0.95rem] text-[#fbf8f5] placeholder:text-[#a89b91]/60 "
    "transition focus:border-[#c68a4c] focus:outline-none focus:ring-2 "
    "focus:ring-[#c68a4c]/35"
)

LTR_INPUT_CLASSES = (
    INPUT_CLASSES
    + " ltr-input text-left bg-[#1a120c] text-[#fbf8f5] dark:bg-[#1a120c]"
)

ARABIC_DIGITS = str.maketrans(
    "٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹",
    "01234567890123456789",
)


def _normalize_digits(value):
    """Convert Eastern Arabic and Persian digits to ASCII digits."""
    return (value or "").translate(ARABIC_DIGITS)


class OrderCreateForm(forms.ModelForm):
    """Collect contact details, the Kuwaiti delivery address and payment choice."""

    class Meta:
        model = Order
        fields = (
            "full_name",
            "phone_number",
            "email",
            "governorate",
            "area",
            "block",
            "street",
            "building_house",
            "apartment_floor",
            "delivery_notes",
            "payment_method",
        )
        widgets = {
            "full_name": forms.TextInput(
                attrs={
                    "class": INPUT_CLASSES,
                    "placeholder": "مثال: محمد أحمد العلي",
                    "autocomplete": "name",
                }
            ),
            "phone_number": forms.TextInput(
                attrs={
                    "class": LTR_INPUT_CLASSES,
                    "placeholder": "965XXXXXXXX",
                    "inputmode": "tel",
                    "autocomplete": "tel",
                    "dir": "ltr",
                }
            ),
            "email": forms.EmailInput(
                attrs={
                    "class": LTR_INPUT_CLASSES,
                    "placeholder": "name@example.com",
                    "inputmode": "email",
                    "autocomplete": "email",
                    "dir": "ltr",
                }
            ),
            "governorate": forms.Select(
                attrs={
                    "class": INPUT_CLASSES + " cursor-pointer appearance-none pe-12",
                }
            ),
            "area": forms.TextInput(
                attrs={
                    "class": INPUT_CLASSES,
                    "placeholder": "مثال: السالمية",
                    "autocomplete": "address-level2",
                }
            ),
            "block": forms.TextInput(
                attrs={
                    "class": INPUT_CLASSES,
                    "placeholder": "مثال: 4",
                    "inputmode": "numeric",
                }
            ),
            "street": forms.TextInput(
                attrs={
                    "class": INPUT_CLASSES,
                    "placeholder": "مثال: شارع 12",
                }
            ),
            "building_house": forms.TextInput(
                attrs={
                    "class": INPUT_CLASSES,
                    "placeholder": "مثال: 25",
                }
            ),
            "apartment_floor": forms.TextInput(
                attrs={
                    "class": INPUT_CLASSES,
                    "placeholder": "مثال: الدور الثالث - شقة 7",
                }
            ),
            "delivery_notes": forms.Textarea(
                attrs={
                    "class": INPUT_CLASSES,
                    "placeholder": (
                        "أي تفاصيل تساعد فريق الورشة أو المندوب: وقت التوصيل، "
                        "علامة مميزة، مدخل الخدمة…"
                    ),
                    "rows": 3,
                }
            ),
            "payment_method": forms.Select(attrs={"class": INPUT_CLASSES}),
        }

    def clean_phone_number(self):
        raw_value = _normalize_digits(self.cleaned_data.get("phone_number") or "").strip()
        compact = re.sub(r"[\s\-().]", "", raw_value)
        match = KUWAIT_PHONE_PATTERN.match(compact)
        if not match:
            raise forms.ValidationError(
                "أدخل رقم هاتف كويتي صحيح من ٨ أرقام، مع رمز الدولة +965 اختيارياً."
            )
        return f"+965{match.group(1)}"

    def clean_full_name(self):
        return (self.cleaned_data.get("full_name") or "").strip()

    def clean_area(self):
        return (self.cleaned_data.get("area") or "").strip()

    def clean_block(self):
        return (self.cleaned_data.get("block") or "").strip()

    def clean_street(self):
        return (self.cleaned_data.get("street") or "").strip()

    def clean_building_house(self):
        return (self.cleaned_data.get("building_house") or "").strip()

    def clean_apartment_floor(self):
        return (self.cleaned_data.get("apartment_floor") or "").strip()

    def clean_delivery_notes(self):
        return (self.cleaned_data.get("delivery_notes") or "").strip()
