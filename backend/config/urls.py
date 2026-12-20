from django.conf import settings
from django.http import HttpRequest, HttpResponse, HttpResponseNotFound
from django.urls import include, path, re_path


def spa_index(request: HttpRequest, *args: object, **kwargs: object) -> HttpResponse:
    """Serve the built Vite index.html at the root (and for any non-API path).

    Read and returned as bytes rather than rendered as a Django template, so the
    bundle's own braces are never interpreted. Hashed assets it references live
    under /static/ and are served by WhiteNoise.
    """
    index = settings.FRONTEND_DIST / "index.html"
    if not index.exists():
        return HttpResponseNotFound(
            "Frontend build not found. Run `npm run build` in frontend/."
        )
    return HttpResponse(index.read_bytes(), content_type="text/html")


urlpatterns = [
    path("api/", include("routing.urls")),
    # Everything else returns the SPA, except /static/ (WhiteNoise) and /api/.
    # /api/ must be excluded: when the api/ include matches the prefix but no
    # inner route resolves, Django falls through to this pattern, so an unknown
    # API path would wrongly return the SPA (200 HTML) instead of a 404.
    re_path(r"^(?!static/|api/).*$", spa_index),
]
