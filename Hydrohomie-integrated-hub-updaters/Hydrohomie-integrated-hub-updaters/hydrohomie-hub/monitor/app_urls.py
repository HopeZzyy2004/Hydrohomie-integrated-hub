from django.urls import path, re_path

from . import appapi

urlpatterns = [
    path("health", appapi.health),
    path("state", appapi.state),
    path("auth/register", appapi.register),
    path("auth/login", appapi.login),
    path("auth/logout", appapi.logout),
    path("me", appapi.me),
    path("messages", appapi.resident_messages),
    path("sos", appapi.sos_create),
    re_path(r"^sos/(?P<pk>\d+)/(?P<action>location|cancel|found)$", appapi.sos_action),
]
