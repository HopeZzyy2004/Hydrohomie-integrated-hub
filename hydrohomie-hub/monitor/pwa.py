"""Serve the resident phone app (the `pwa/` folder) at /app/."""
from django.conf import settings
from django.views.static import serve

# The hub's normal policy blocks outside scripts and GPS. The phone app needs the Leaflet
# map library (unpkg) and OpenStreetMap tiles, and the phone's location.
APP_CSP = ("default-src 'self'; script-src 'self' https://unpkg.com; "
           "style-src 'self' 'unsafe-inline' https://unpkg.com; "
           "img-src 'self' data: blob: https://*.tile.openstreetmap.org https://unpkg.com; "
           "media-src 'self' data: blob:; connect-src 'self'; manifest-src 'self'; worker-src 'self'; "
           "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'")


def serve_pwa(request, path=""):
    response = serve(request, path or "index.html", document_root=settings.BASE_DIR / "pwa")
    response["Content-Security-Policy"] = APP_CSP
    response["Permissions-Policy"] = "geolocation=(self), camera=(), microphone=()"
    response["Cache-Control"] = "no-cache"
    response["Service-Worker-Allowed"] = "/app/"
    return response
