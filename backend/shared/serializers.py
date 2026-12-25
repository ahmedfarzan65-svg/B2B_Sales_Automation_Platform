from rest_framework import serializers


class ScopedPrimaryKey(serializers.PrimaryKeyRelatedField):
    """A related-object field that only resolves records of the active workspace."""

    def get_queryset(self):
        qs = super().get_queryset()
        request = self.context.get("request")
        workspace = getattr(request, "workspace", None)
        return qs.filter(workspace_id=workspace.id) if workspace else qs.none()


class WorkspaceModelSerializer(serializers.ModelSerializer):
    serializer_related_field = ScopedPrimaryKey

    def build_relational_field(self, field_name, relation_info):
        cls, kwargs = super().build_relational_field(field_name, relation_info)
        model = relation_info.related_model
        if not any(f.name == "workspace" for f in model._meta.fields) and cls is ScopedPrimaryKey:
            cls = serializers.PrimaryKeyRelatedField
        return cls, kwargs
