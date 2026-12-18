import json
import re
from pathlib import Path

from django.db import transaction
from django.utils.text import slugify
from rest_framework import serializers

from store.currency import format_kwd
from store.models import (
    Category,
    Product,
    ProductMedia,
    ProductSpecification,
)

SPECIFICATION_FIELD_PATTERN = re.compile(
    r"^specifications\[(\d+)\]\[(spec_name|spec_value)\]$"
)
MEDIA_FIELD_PATTERN = re.compile(
    r"^media\[(\d+)\]\[(image|model_3d|is_Feature)\]$"
)
TOP_LEVEL_ASSET_FIELDS = ("image", "model_3d", "is_Feature")

class CategorySummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ("id", "name", "slug")


class CategorySerializer(serializers.ModelSerializer):
    product_count = serializers.SerializerMethodField()

    class Meta:
        model = Category
        fields = ("id", "name", "slug", "description", "product_count")
        extra_kwargs = {
            "slug": {"required": False, "allow_blank": True},
            "description": {"required": False, "allow_blank": True},
        }

    def get_product_count(self, obj):
        annotated_count = getattr(obj, "product_count", None)
        if annotated_count is not None:
            return annotated_count
        return obj.products.filter(is_active=True).count()

    def validate_name(self, value):
        queryset = Category.objects.filter(name__iexact=value)
        if self.instance is not None:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError("A category with this name already exists.")
        return value

    def validate_slug(self, value):
        if not value:
            return value
        normalized = slugify(value)
        queryset = Category.objects.filter(slug=normalized)
        if self.instance is not None:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError("A category with this slug already exists.")
        return normalized


class ProductVendorSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    username = serializers.CharField(read_only=True)
    is_vendor = serializers.BooleanField(read_only=True)


class ProductSpecificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductSpecification
        fields = ("id", "spec_name", "spec_value")
        read_only_fields = ("id",)


class ProductMediaSerializer(serializers.ModelSerializer):
    image_url = serializers.SerializerMethodField()
    model_3d_url = serializers.SerializerMethodField()

    class Meta:
        model = ProductMedia
        fields = (
            "id",
            "image",
            "image_url",
            "model_3d",
            "model_3d_url",
            "is_Feature",
        )
        read_only_fields = ("id", "image_url", "model_3d_url")
        extra_kwargs = {
            "image": {"required": False, "allow_null": True},
            "model_3d": {"required": False, "allow_null": True},
        }

    def get_image_url(self, obj):
        return self._absolute_file_url(obj.image)

    def get_model_3d_url(self, obj):
        return self._absolute_file_url(obj.model_3d)

    def _absolute_file_url(self, file_field):
        if not file_field or not file_field.name:
            return None
        try:
            url = file_field.url
        except ValueError:
            return None
        request = self.context.get("request")
        return request.build_absolute_uri(url) if request is not None else url

    def validate_image(self, value):
        if value and value.size > 10 * 1024 * 1024:
            raise serializers.ValidationError("Images must be 10 MB or smaller.")
        return value

    def validate_model_3d(self, value):
        if not value:
            return value
        extension = Path(value.name).suffix.lower()
        if extension not in (".glb", ".gltf"):
            raise serializers.ValidationError("Only .glb and .gltf 3D files are supported.")
        if value.size > 50 * 1024 * 1024:
            raise serializers.ValidationError("3D model files must be 50 MB or smaller.")
        return value

    def validate(self, attrs):
        image = attrs.get("image", getattr(self.instance, "image", None))
        model_3d = attrs.get("model_3d", getattr(self.instance, "model_3d", None))
        if not image and not model_3d:
            raise serializers.ValidationError(
                "Provide an image, a 3D model, or both for each media entry."
            )
        return attrs


class ProductSerializer(serializers.ModelSerializer):
    vendor = ProductVendorSerializer(read_only=True)
    category = serializers.PrimaryKeyRelatedField(queryset=Category.objects.all())
    category_detail = CategorySummarySerializer(source="category", read_only=True)
    slug = serializers.SlugField(required=False, allow_blank=True)
    specifications = ProductSpecificationSerializer(many=True, required=False)
    media = ProductMediaSerializer(many=True, required=False)
    effective_price = serializers.DecimalField(
        max_digits=13,
        decimal_places=3,
        read_only=True,
    )
    price_display = serializers.SerializerMethodField()
    effective_price_display = serializers.SerializerMethodField()
    discount_percentage = serializers.DecimalField(
        max_digits=5,
        decimal_places=2,
        read_only=True,
    )

    class Meta:
        model = Product
        fields = (
            "id",
            "vendor",
            "category",
            "category_detail",
            "title",
            "slug",
            "description",
            "price",
            "discount_price",
            "effective_price",
            "price_display",
            "effective_price_display",
            "discount_percentage",
            "stock_quantity",
            "is_active",
            "specifications",
            "media",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "vendor",
            "effective_price",
            "discount_percentage",
            "created_at",
            "updated_at",
        )
        extra_kwargs = {
            "description": {"required": False, "allow_blank": True},
            "discount_price": {"required": False, "allow_null": True},
            "is_active": {"required": False},
        }

    def get_price_display(self, product):
        return format_kwd(product.price)

    def get_effective_price_display(self, product):
        return format_kwd(product.effective_price)

    def to_internal_value(self, data):
        normalized_data = self._normalize_upload_payload(data)
        return super().to_internal_value(normalized_data)

    def _normalize_upload_payload(self, data):
        if not hasattr(data, "keys"):
            return data

        if not hasattr(data, "getlist"):
            normalized = dict(data)
            for field_name in ("specifications", "media"):
                value = normalized.get(field_name)
                if isinstance(value, str):
                    normalized[field_name] = self._parse_json_array(value, field_name)
            return normalized

        normalized = {}
        specification_buckets = {}
        media_buckets = {}
        top_level_assets = {}

        for key in data.keys():
            if key in TOP_LEVEL_ASSET_FIELDS:
                values = data.getlist(key)
                top_level_assets[key] = values[-1] if values else None
                continue

            specification_match = SPECIFICATION_FIELD_PATTERN.match(key)
            if specification_match:
                index, field_name = specification_match.groups()
                media_index = int(index)
                values = data.getlist(key)
                specification_buckets.setdefault(media_index, {})[field_name] = (
                    values[-1] if values else None
                )
                continue

            media_match = MEDIA_FIELD_PATTERN.match(key)
            if media_match:
                index, field_name = media_match.groups()
                media_index = int(index)
                values = data.getlist(key)
                media_buckets.setdefault(media_index, {})[field_name] = (
                    values[-1] if values else None
                )
                continue

            values = data.getlist(key)
            normalized[key] = values[-1] if len(values) == 1 else values

        raw_specifications = normalized.pop("specifications", None)
        if specification_buckets:
            normalized["specifications"] = [
                specification_buckets[index] for index in sorted(specification_buckets)
            ]
        elif raw_specifications not in (None, ""):
            normalized["specifications"] = self._parse_json_array(
                raw_specifications,
                "specifications",
            )

        raw_media = normalized.pop("media", None)
        parsed_media = None
        if raw_media not in (None, ""):
            parsed_media = self._parse_json_array(raw_media, "media")

        if media_buckets:
            media_entries = [
                dict(media_buckets[index]) for index in sorted(media_buckets)
            ]
            if parsed_media:
                for index, metadata in enumerate(parsed_media):
                    if index < len(media_entries):
                        media_entries[index] = {**metadata, **media_entries[index]}
                    else:
                        media_entries.append(dict(metadata))
            normalized["media"] = media_entries
        elif parsed_media is not None:
            normalized["media"] = parsed_media

        top_level_assets = {
            key: value
            for key, value in top_level_assets.items()
            if value not in (None, "")
        }
        if top_level_assets and (
            top_level_assets.get("image") or top_level_assets.get("model_3d")
        ):
            media_entries = normalized.setdefault("media", [])
            if not media_entries:
                media_entries.append(dict(top_level_assets))
            else:
                first_entry = dict(media_entries[0])
                for key, value in top_level_assets.items():
                    if key not in first_entry or first_entry[key] in (None, ""):
                        first_entry[key] = value
                media_entries[0] = first_entry

        return normalized

    def _parse_json_array(self, raw_value, field_name):
        if isinstance(raw_value, list):
            parsed = raw_value
        else:
            try:
                parsed = json.loads(raw_value)
            except (TypeError, ValueError) as exc:
                raise serializers.ValidationError(
                    {field_name: "Submit a valid JSON array."}
                ) from exc
        if not isinstance(parsed, list):
            raise serializers.ValidationError({field_name: "Submit a JSON array."})
        return parsed

    def validate_slug(self, value):
        if not value:
            return value
        normalized = slugify(value)
        queryset = Product.objects.filter(slug=normalized)
        if self.instance is not None:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError("A product with this slug already exists.")
        return normalized

    def validate_specifications(self, value):
        seen_names = set()
        for specification in value:
            name = specification["spec_name"].strip().lower()
            if name in seen_names:
                raise serializers.ValidationError(
                    f"Specification '{specification['spec_name']}' is duplicated."
                )
            seen_names.add(name)
        return value

    def validate_media(self, value):
        featured_entries = sum(1 for item in value if item.get("is_Feature"))
        if featured_entries > 1:
            raise serializers.ValidationError("Only one media entry can be featured.")
        return value

    def validate(self, attrs):
        instance = self.instance
        price = attrs.get("price", instance.price if instance else None)
        discount_price = attrs.get(
            "discount_price",
            instance.discount_price if instance else None,
        )
        if discount_price is not None and price is not None and discount_price > price:
            raise serializers.ValidationError(
                {"discount_price": "Discount price cannot be greater than the regular price."}
            )
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        request = self.context.get("request")
        if request is None or not request.user.is_authenticated:
            raise serializers.ValidationError(
                {"detail": "An authenticated vendor or staff account is required."}
            )

        specifications_data = validated_data.pop("specifications", [])
        media_data = validated_data.pop("media", [])

        product = Product.objects.create(vendor=request.user, **validated_data)

        ProductSpecification.objects.bulk_create(
            [
                ProductSpecification(
                    product=product,
                    spec_name=specification_data["spec_name"],
                    spec_value=specification_data["spec_value"],
                )
                for specification_data in specifications_data
            ]
        )

        for media_entry in media_data:
            ProductMedia.objects.create(product=product, **media_entry)

        return product

    @transaction.atomic
    def update(self, instance, validated_data):
        specifications_data = validated_data.pop("specifications", None)
        media_data = validated_data.pop("media", None)

        instance = super().update(instance, validated_data)

        if specifications_data is not None:
            instance.specifications.all().delete()
            ProductSpecification.objects.bulk_create(
                [
                    ProductSpecification(
                        product=instance,
                        spec_name=specification_data["spec_name"],
                        spec_value=specification_data["spec_value"],
                    )
                    for specification_data in specifications_data
                ]
            )

        if media_data is not None:
            instance.media.all().delete()
            for media_entry in media_data:
                ProductMedia.objects.create(product=instance, **media_entry)

        return instance
