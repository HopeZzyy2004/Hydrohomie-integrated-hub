from django.urls import path
from django.views.generic import RedirectView

from . import pages

urlpatterns = [
    path("", RedirectView.as_view(url="/dashboard/")),
    path("robots.txt", pages.robots_txt, name="robots"),
    path("dashboard/", pages.MonitoringView.as_view(), name="dashboard"),
    path("dashboard/thresholds/", pages.ThresholdListView.as_view(), name="thresholds"),
    path("dashboard/thresholds/add/", pages.ThresholdCreateView.as_view(), name="threshold-add"),
    path("dashboard/thresholds/<int:pk>/edit/", pages.ThresholdUpdateView.as_view(), name="threshold-edit"),
    path("dashboard/announcements/", pages.AnnouncementListView.as_view(), name="announcements"),
    path("dashboard/announcements/add/", pages.AnnouncementCreateView.as_view(), name="announcement-add"),
    path("dashboard/announcements/<int:pk>/edit/", pages.AnnouncementUpdateView.as_view(), name="announcement-edit"),
    path("dashboard/announcements/<int:pk>/delete/", pages.AnnouncementDeleteView.as_view(), name="announcement-delete"),
    path("dashboard/residents/", pages.ResidentListView.as_view(), name="residents"),
    path("dashboard/residents/add/", pages.ResidentCreateView.as_view(), name="resident-add"),
    path("dashboard/residents/<int:pk>/edit/", pages.ResidentUpdateView.as_view(), name="resident-edit"),
    path("dashboard/residents/<int:pk>/delete/", pages.ResidentDeleteView.as_view(), name="resident-delete"),
    path("dashboard/sms-log/", pages.SMSLogListView.as_view(), name="sms-log"),
    path("dashboard/public-site/", pages.PublicSiteView.as_view(), name="public-site"),
    path("dashboard/public-site/send/", pages.PublicSiteSendView.as_view(), name="public-site-send"),
    path("dashboard/public-site/zones/<int:pk>/", pages.NodePublicUpdateView.as_view(), name="public-site-zone"),
    path("setup/", pages.SetupView.as_view(), name="setup"),
    path("dashboard/nodes/", pages.NodeListView.as_view(), name="nodes"),
    path("dashboard/nodes/add/", pages.NodeCreateView.as_view(), name="node-add"),
    path("dashboard/nodes/<int:pk>/edit/", pages.NodeUpdateView.as_view(), name="node-edit"),
    path("dashboard/system/", pages.SystemStatusView.as_view(), name="system-status"),
    
    path("dashboard/settings/", pages.ControlSettingsView.as_view(), name="control-settings"),
    
    path("dashboard/users/", pages.UserListView.as_view(), name="users"),
    path("dashboard/users/add/", pages.UserCreateView.as_view(), name="user-add"),
    path("dashboard/users/<int:pk>/edit/", pages.UserEditView.as_view(), name="user-edit"),
    path("dashboard/audit/", pages.AuditLogView.as_view(), name="audit-log"),
    path("dashboard/sos/", pages.SosListView.as_view(), name="sos"),
    path("dashboard/sos/data/", pages.SosDataView.as_view(), name="sos-data"),
    path("dashboard/sos/<int:pk>/status/", pages.SosStatusView.as_view(), name="sos-status"),
    path("dashboard/app-accounts/", pages.AppAccountListView.as_view(), name="app-accounts"),
    path("dashboard/app-accounts/<int:pk>/toggle/", pages.AppAccountToggleView.as_view(), name="app-account-toggle"),
    path("dashboard/app-accounts/<int:pk>/signout/", pages.AppAccountSignOutView.as_view(), name="app-account-signout"),
    path("dashboard/app-accounts/<int:pk>/password/", pages.AppAccountPasswordView.as_view(), name="app-account-password"),
    path("dashboard/app-accounts/<int:pk>/erase/", pages.AppAccountEraseView.as_view(), name="app-account-erase"),
    path("dashboard/centers/", pages.CenterListView.as_view(), name="centers"),
    path("dashboard/centers/add/", pages.CenterCreateView.as_view(), name="center-add"),
    path("dashboard/centers/<int:pk>/edit/", pages.CenterUpdateView.as_view(), name="center-edit"),
    path("dashboard/centers/<int:pk>/delete/", pages.CenterDeleteView.as_view(), name="center-delete"),
]