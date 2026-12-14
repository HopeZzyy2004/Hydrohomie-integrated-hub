from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

from monitor import pwa

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/app/", include("monitor.app_urls")),
    path("api/", include("monitor.api_urls")),
    path("app", RedirectView.as_view(url="/app/")),
    path("app/", pwa.serve_pwa),
    path("app/maps-config.js", pwa.maps_config),
    path("app/<path:path>", pwa.serve_pwa),
    path("accounts/", include("django.contrib.auth.urls")),
    path("", include("monitor.urls")),
]