from rest_framework import serializers

from .models import APIKey, WebhookDelivery, WebhookEndpoint
from .services import EVENT_TYPES


class APIKeySerializer(serializers.ModelSerializer):
    class Meta:
        model = APIKey
        fields = ["id", "label", "prefix", "scopes", "rate_limit_per_minute", "created_at", "last_used_at",
                  "revoked_at"]


class APIKeyIn(serializers.Serializer):
    label = serializers.CharField(max_length=80)
    scopes = serializers.ListField(child=serializers.CharField(max_length=40), min_length=1, max_length=60)
    rate_limit_per_minute = serializers.IntegerField(min_value=1, max_value=600, default=60)


class EndpointSerializer(serializers.ModelSerializer):
    class Meta:
        model = WebhookEndpoint
        fields = ["id", "url", "event_types", "active", "created_at"]


class EndpointIn(serializers.Serializer):
    url = serializers.URLField(max_length=500)
    event_types = serializers.ListField(child=serializers.ChoiceField(EVENT_TYPES), min_length=1)


class EndpointPatch(serializers.Serializer):
    active = serializers.BooleanField(required=False)
    event_types = serializers.ListField(child=serializers.ChoiceField(EVENT_TYPES), min_length=1, required=False)


class DeliverySerializer(serializers.ModelSerializer):
    class Meta:
        model = WebhookDelivery
        fields = ["id", "event_type", "event_id", "status", "attempts", "response_status", "next_attempt_at",
                  "created_at"]


class TestIn(serializers.Serializer):
    endpoint_id = serializers.UUIDField()


class HookIn(serializers.Serializer):
    target_url = serializers.URLField(max_length=500)
    event = serializers.ChoiceField(EVENT_TYPES)
