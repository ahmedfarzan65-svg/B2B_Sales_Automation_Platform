from rest_framework import serializers

from .models import Company, CustomFieldDefinition


class CompanyOut(serializers.ModelSerializer):
    domain = serializers.CharField(source="normalized_domain", allow_null=True)
    contact_count = serializers.IntegerField(required=False)

    class Meta:
        model = Company
        fields = ["id", "name", "domain", "website_url", "industry", "employee_count", "revenue_band",
                  "geography", "description", "attributes", "contact_count", "created_at", "updated_at"]


class CompanyIn(serializers.Serializer):
    name = serializers.CharField(max_length=200, required=False)
    domain = serializers.CharField(max_length=253, required=False, allow_blank=True)
    website_url = serializers.CharField(max_length=500, required=False, allow_blank=True)
    industry = serializers.CharField(max_length=100, required=False, allow_blank=True)
    employee_count = serializers.IntegerField(min_value=0, max_value=10_000_000, required=False, allow_null=True)
    revenue_band = serializers.CharField(max_length=40, required=False, allow_blank=True)
    geography = serializers.CharField(max_length=100, required=False, allow_blank=True)
    description = serializers.CharField(max_length=5000, required=False, allow_blank=True)
    attributes = serializers.DictField(required=False)
    custom = serializers.DictField(required=False)


class MergeIn(serializers.Serializer):
    primary_id = serializers.UUIDField()
    duplicate_ids = serializers.ListField(child=serializers.UUIDField(), min_length=1, max_length=50)


class CustomFieldSerializer(serializers.ModelSerializer):
    class Meta:
        model = CustomFieldDefinition
        fields = ["id", "entity_type", "key", "label", "field_type"]
