"""Serve the resident phone app (the `pwa/` folder) at /app/."""
import json

from django.conf import settings
from django.http import HttpResponse
from django.views.static import serve

# The hub's normal policy blocks outside scripts and GPS. The phone app needs the Leaflet
# map library (unpkg) and OpenStreetMap tiles, and the phone's location.
_BASE_CSP = ("default-src 'self'; script-src 'self' https://unpkg.com; "
           "style-src 'self' 'unsafe-inline' https://unpkg.com; "
           "img-src 'self' data: blob: https://*.tile.openstreetmap.org https://unpkg.com; "
           "media-src 'self' data: blob:; connect-src 'self'; manifest-src 'self'; worker-src 'self'; "
           "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'")


# Google Maps needs these extra sources (only added when a key is set).
_GOOGLE = {"script-src": " https://maps.googleapis.com https://*.gstatic.com https://*.google.com",
           "style-src": " https://fonts.googleapis.com https://*.gstatic.com",
           "img-src": " https://*.googleapis.com https://*.gstatic.com https://*.google.com https://*.googleusercontent.com",
           "connect-src": " https://*.googleapis.com https://*.google.com https://*.gstatic.com",
           "font-src": " https://fonts.gstatic.com data:"}


def app_csp():
    csp = _BASE_CSP
    if not getattr(settings, "GOOGLE_MAPS_API_KEY", ""):
        return csp
    parts = [p.strip() for p in csp.split(";") if p.strip()]
    seen = set()
    for i, part in enumerate(parts):
        name = part.split()[0]
        if name in _GOOGLE:
            parts[i] = part + _GOOGLE[name]
            seen.add(name)
    parts += [name + " 'self'" + extra for name, extra in _GOOGLE.items() if name not in seen]
    return "; ".join(parts)


def maps_config(request):
    """Tells the phone app which map to use. The key is a browser key: restrict it by web address in Google Cloud."""
    key = getattr(settings, "GOOGLE_MAPS_API_KEY", "")
    response = HttpResponse("window.HH_MAPS = " + json.dumps({"google": key}) + ";\n",
                            content_type="application/javascript")
    response["Content-Security-Policy"] = app_csp()
    response["Cache-Control"] = "no-cache"
    return response


def serve_pwa(request, path=""):
    response = serve(request, path or "index.html", document_root=settings.BASE_DIR / "pwa")
    response["Content-Security-Policy"] = app_csp()
    response["Permissions-Policy"] = "geolocation=(self), camera=(), microphone=()"
    response["Cache-Control"] = "no-cache"
    response["Service-Worker-Allowed"] = "/app/"
    return response
