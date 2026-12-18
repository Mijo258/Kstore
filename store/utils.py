from django.utils.text import slugify


def generate_unique_slug(instance, source_value, slug_field_name="slug"):
    """
    Build a URL-safe slug unique within ``instance``'s model.

    If the preferred slug is already used, numeric suffixes are appended while
    respecting the model field's ``max_length``.
    """
    model = instance.__class__
    slug_field = model._meta.get_field(slug_field_name)
    max_length = slug_field.max_length or 50
    fallback = getattr(instance, "title", None) or getattr(instance, "name", None)
    base = slugify(str(source_value or fallback or model._meta.model_name))
    base = base[:max_length] or model._meta.model_name

    queryset = model._default_manager.all()
    if instance.pk is not None:
        queryset = queryset.exclude(pk=instance.pk)

    candidate = base
    suffix_number = 2
    while queryset.filter(**{slug_field_name: candidate}).exists():
        suffix = f"-{suffix_number}"
        candidate = f"{base[: max_length - len(suffix)]}{suffix}"
        suffix_number += 1
    return candidate
