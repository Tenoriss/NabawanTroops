"""Temporary, cookie-independent sessions for the embedded, fictional demo only.

A panel gets a new anonymous session. It cannot import or export a browser session.
The random handle lives in the current document, never in a link or persistent storage.
The same Django authentication, CSRF and ownership checks apply to all panel requests.
"""

import secrets
from hashlib import sha256

from django.conf import settings
from django.contrib.auth.decorators import login_not_required
from django.contrib.sessions.backends.base import UpdateError
from django.contrib.sessions.backends.cache import SessionStore
from django.contrib.sessions.middleware import SessionMiddleware
from django.core.cache import cache
from django.http import Http404, JsonResponse
from django.middleware.csrf import get_token
from django.urls import reverse
from django.views.decorators.http import require_GET

TTL = 30 * 60


class PanelSession(SessionStore):
    cache_key_prefix = "siakad.demo.panel:"

    def get_expiry_age(self, **kwargs):
        return min(TTL, super().get_expiry_age(**kwargs))


def handle_key(handle):
    return "siakad.demo.handle:" + sha256(handle.encode()).hexdigest()


def issue_handle(session):
    handle = secrets.token_urlsafe(32)
    cache.set(handle_key(handle), session.session_key, TTL)
    return handle


def expired():
    return JsonResponse({"expired": True}, status=401)


@login_not_required
@require_GET
def start_panel(request):
    if not settings.PREVIEW or not isinstance(request.session, PanelSession):
        raise Http404
    request.session.create()
    return JsonResponse({"access": issue_handle(request.session), "csrf": get_token(request)})


class PreviewSessions(SessionMiddleware):
    """Keep the normal cookie transport for standalone requests, independent of the panel."""

    def process_request(self, request):
        if not settings.PREVIEW:
            return super().process_request(request)
        if request.path_info == reverse("start-panel") and request.method == "GET":
            request.session = PanelSession()
            return None
        handle = request.headers.get("X-Siakad-Panel")
        if handle is None:
            return super().process_request(request)
        if len(handle) != 43:
            return expired()
        key = handle_key(handle)
        session_id = cache.get(key)
        if not session_id:
            return expired()
        request.session = PanelSession(session_id)
        if not request.session.keys():
            return expired()
        request.panel_binding = (key, session_id)
        return None

    def process_response(self, request, response):
        session = getattr(request, "session", None)
        if not isinstance(session, PanelSession):
            return super().process_response(request, response)
        if session.modified and not session.is_empty() and response.status_code < 500:
            try:
                session.save()
            except UpdateError:
                return expired()
        binding = getattr(request, "panel_binding", None)
        if not binding:
            return response
        key, previous_id = binding
        changed = previous_id != session.session_key
        if changed:
            cache.delete(key)
        elif session.modified:
            cache.touch(key, TTL)
        # Return redirects as data so the client can use a rotated handle after login
        # and discard it immediately on logout. Never put a handle in a redirect URL.
        if response.status_code in (301, 302, 303):
            data = {"redirect": response["Location"]}
            if changed:
                data["access"] = issue_handle(session) if session.session_key else None
            return JsonResponse(data)
        return response
