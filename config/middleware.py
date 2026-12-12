from http.cookies import Morsel

from django.conf import settings
from django.utils.cache import add_never_cache_headers


class PreviewCookie(Morsel):
    """CHIPS for an embedded HTTPS demo, also on Python versions before 3.14."""

    def OutputString(self, attrs=None):
        return super().OutputString(attrs) + "; Partitioned"


def partition_cookies(response):
    for name, source in response.cookies.items():
        cookie = PreviewCookie()
        cookie.set(name, source.value, source.coded_value)
        cookie.update(source)
        response.cookies[name] = cookie


class PageHeaders:
    """Do not cache academic information on shared devices. Assets are served separately."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if settings.PREVIEW and request.get_host().split(":")[0].endswith(".e2b.app"):
            # The embedded preview always terminates TLS upstream. Keep exact-origin CSRF checks.
            request.META["HTTP_X_FORWARDED_PROTO"] = "https"
        response = self.get_response(request)
        if settings.PREVIEW:
            partition_cookies(response)
        add_never_cache_headers(response)
        response["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; "
            "img-src 'self' data:; " + ("" if settings.PREVIEW else "frame-ancestors 'none'")
        )
        response["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        return response
