from django.http import JsonResponse


class ApiErrorResponseMiddleware:
    """Render Django-generated errors under /api/ as JSON, including URL misses."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if not request.path_info.startswith("/api/") or response.status_code < 400:
            return response

        media_type = response.headers.get("Content-Type", "").split(";", 1)[0]
        if media_type == "application/json":
            return response

        headers = {
            name: value
            for name, value in response.headers.items()
            if name.lower() not in {"content-type", "content-length", "content-encoding", "etag"}
        }
        json_response = JsonResponse(
            {"detail": response.reason_phrase},
            status=response.status_code,
            headers=headers,
        )
        json_response.cookies.update(response.cookies)
        return json_response
