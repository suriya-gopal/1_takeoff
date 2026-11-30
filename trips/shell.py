"""Pages that belong to the app shell: menu, legal pages, installable-app files."""

from pathlib import Path

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.templatetags.static import static
from django.views.decorators.cache import never_cache

from .ai import retrieval


@login_required
def more(request):
    return render(request, "trips/more.html")


def terms(request):
    return render(request, "trips/terms.html")


def privacy(request):
    return render(request, "trips/privacy.html", {
        "gemini_fallback": settings.AI_ASK_GEMINI_FALLBACK, "question_check": settings.AI_QUESTION_CHECK,
    })


def photo_credits(request):
    return render(request, "trips/photo_credits.html", {"cities": retrieval.city_photos()})


def offline(request):
    return render(request, "trips/offline.html")


def manifest(request):
    """Lets a phone offer "Add to Home Screen" and open TakeOff like an app."""
    return JsonResponse(
        {
            "name": "TakeOff",
            "short_name": "TakeOff",
            "description": "Plan together. Travel together.",
            "start_url": "/",
            "scope": "/",
            "display": "standalone",
            "background_color": "#f4f7fc",
            "theme_color": "#0b2f6b",
            "icons": [
                {"src": static("trips/img/icon-192.png"), "sizes": "192x192", "type": "image/png"},
                {"src": static("trips/img/icon-512.png"), "sizes": "512x512", "type": "image/png"},
            ],
        },
        content_type="application/manifest+json",
    )


@never_cache
def service_worker(request):
    """Served from the site root, because a service worker only controls pages below its own path."""
    path = Path(__file__).resolve().parent / "static" / "trips" / "js" / "sw.js"
    return HttpResponse(path.read_text(), content_type="text/javascript")
