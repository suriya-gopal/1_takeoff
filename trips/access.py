"""
Access control shared by the JSON API.

Pages use Django's own @login_required / LoginRequiredMixin, which redirect a visitor who is not
signed in to the login page. A script or chart reading an API cannot follow a login page, so
protected APIs answer with a 401 JSON error instead of an HTML redirect.
"""

from functools import wraps

from django.http import JsonResponse
from django.shortcuts import resolve_url
from django.conf import settings


def api_login_required(view_func):
    """Allow the API call only for a signed-in user; otherwise answer 401 with a JSON error."""

    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return JsonResponse(
                {
                    "error": "Authentication required. Log in to use this API.",
                    "login_url": resolve_url(settings.LOGIN_URL),
                },
                status=401,
            )
        return view_func(request, *args, **kwargs)

    return wrapper


def api_staff_required(view_func):
    """Like api_login_required, and also only for staff accounts; other signed-in users get a 403 JSON error."""

    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if request.user.is_authenticated and not request.user.is_staff:
            return JsonResponse({"error": "Staff only."}, status=403)
        return view_func(request, *args, **kwargs)

    return api_login_required(wrapper)


def client_address(request):
    """
    The address a request came from, for per-address limits. Behind a proxy every request seems to come from the
    proxy, so the last X-Forwarded-For entry is used: the one our proxy added (earlier ones can be made up).
    """
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if settings.BEHIND_PROXY and forwarded:
        return forwarded.split(",")[-1].strip()
    return request.META.get("REMOTE_ADDR", "")
