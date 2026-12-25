from rest_framework import serializers

from .models import LEAD_STATUSES, Lead


class LeadOut(serializers.ModelSerializer):
    contact = serializers.SerializerMethodField()
    company = serializers.SerializerMethodField()
    owner = serializers.SerializerMethodField()
    icp_version_id = serializers.UUIDField(allow_null=True)
    score = serializers.FloatField()
    fit_score = serializers.FloatField()
    engagement_score = serializers.FloatField()

    class Meta:
        model = Lead
        fields = ["id", "contact", "company", "owner", "icp_version_id", "status", "score", "fit_score",
                  "engagement_score", "tags", "source", "created_at", "updated_at"]

    def get_contact(self, obj):
        c = obj.contact
        if not c:
            return None
        return {"id": str(c.id), "first_name": c.first_name, "last_name": c.last_name, "email": c.email,
                "email_status": c.email_status, "job_title": c.job_title, "phone": c.phone,
                "linkedin_url": c.linkedin_url, "quality_score": c.attributes.get("quality_score", 0)}

    def get_company(self, obj):
        c = obj.company or (obj.contact.company if obj.contact else None)
        if not c:
            return None
        return {"id": str(c.id), "name": c.name, "domain": c.normalized_domain, "industry": c.industry,
                "geography": c.geography, "employee_count": c.employee_count}

    def get_owner(self, obj):
        return {"id": str(obj.owner_id), "name": obj.owner.full_name} if obj.owner_id else None


class LeadIn(serializers.Serializer):
    contact_id = serializers.UUIDField(required=False)
    company_id = serializers.UUIDField(required=False)
    contact = serializers.DictField(required=False)
    company = serializers.DictField(required=False)
    icp_version_id = serializers.UUIDField(required=False, allow_null=True)


class LeadPatch(serializers.Serializer):
    status = serializers.ChoiceField(LEAD_STATUSES, required=False)
    tags = serializers.ListField(child=serializers.CharField(max_length=40), max_length=30, required=False)
    owner_id = serializers.UUIDField(required=False, allow_null=True)


class BulkIn(serializers.Serializer):
    ids = serializers.ListField(child=serializers.UUIDField(), min_length=1, max_length=1000)
    action = serializers.CharField()
    tags = serializers.ListField(child=serializers.CharField(max_length=40), max_length=30, required=False)
    status = serializers.ChoiceField(LEAD_STATUSES, required=False)
    list_id = serializers.UUIDField(required=False)
    from_list_id = serializers.UUIDField(required=False)
    owner_id = serializers.UUIDField(required=False, allow_null=True)


class MergeIn(serializers.Serializer):
    primary_id = serializers.UUIDField()
    duplicate_ids = serializers.ListField(child=serializers.UUIDField(), min_length=1, max_length=50)


class PreviewIn(serializers.Serializer):
    file = serializers.FileField()
    mapping = serializers.CharField(required=False, help_text="JSON object {column: field}")


class CommitIn(serializers.Serializer):
    preview_id = serializers.UUIDField()
    dedupe_mode = serializers.ChoiceField(["merge_review", "skip", "merge", "overwrite"], default="merge_review")
    list_id = serializers.UUIDField(required=False, allow_null=True)
    list_name = serializers.CharField(max_length=120, required=False, allow_blank=True)
    tags = serializers.ListField(child=serializers.CharField(max_length=40), max_length=20, required=False)
    purchased = serializers.BooleanField(default=False)
    icp_version_id = serializers.UUIDField(required=False, allow_null=True)
