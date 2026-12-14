from django.urls import path, re_path
from django.views.generic import RedirectView

from . import appapi, deviceapi, pwa, seo, views
from pages.api import ingest

urlpatterns = [
    path("", views.HomeView.as_view(), name="home"),
    path("sitemap.xml", seo.sitemap_xml, name="sitemap"),
    path("robots.txt", seo.robots_txt, name="robots"),
    path("health/", views.health, name="health"),
    path("app", RedirectView.as_view(url="/app/"), name="app-redirect"),
    path("app/", pwa.serve_pwa, name="app"),
    re_path(r"^app/(?P<path>.+)$", pwa.serve_pwa),
    path("api/app/health", appapi.health, name="app-health"),
    path("api/app/state", appapi.state, name="app-state"),
    path("api/app/me", appapi.not_signed_in, name="app-me"),
    path("api/app/auth/login", appapi.closed, name="app-login"),
    path("api/app/auth/register", appapi.closed, name="app-register"),
    path("api/app/auth/logout", appapi.closed, name="app-logout"),
    path("api/app/sos", appapi.closed, name="app-sos"),
    re_path(r"^api/app/sos/(?P<pk>\d+)/(?P<action>location|cancel|found)$", appapi.closed),
    path("<slug:slug>/", views.info_page, name="info"),
    path("api/ingest/", ingest, name="ingest"),
    path("api/device/v1/enroll/", deviceapi.enroll, name="device-enroll"),
    path("api/device/v1/ping/", deviceapi.ping, name="device-ping"),
]
