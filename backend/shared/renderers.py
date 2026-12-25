from rest_framework.renderers import JSONRenderer


class EnvelopeRenderer(JSONRenderer):
    def render(self, data, accepted_media_type=None, renderer_context=None):
        ctx = renderer_context or {}
        response, request = ctx.get("response"), ctx.get("request")
        view = ctx.get("view")
        if response is None or response.status_code == 204 or type(view).__name__ == "SpectacularAPIView":
            return super().render(data, accepted_media_type, renderer_context)
        meta = {"request_id": getattr(request, "request_id", None)}
        if response.status_code >= 400:
            body = {"error": {**(data or {}), **meta}}
        elif isinstance(data, dict) and "__page__" in data:
            body = {"data": data["results"], "meta": {**meta, **data["__page__"]}}
        else:
            body = {"data": data, "meta": meta}
        return super().render(body, accepted_media_type, renderer_context)
