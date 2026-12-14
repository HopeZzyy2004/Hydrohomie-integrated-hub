from django.contrib import admin, messages
from django.utils import timezone

from .models import (AuditLog, DeviceToken, EnrollmentCode, HubHeartbeat, PublicAlert,
                     PublicAnnouncement, ZoneStatus)
from .security import audit, client_ip

admin.site.register(ZoneStatus, list_display=("name", "state", "level_cm", "measured_at", "received_at"))
admin.site.register(PublicAlert, list_display=("zone_name", "severity", "started_at", "ended_at"))
admin.site.register(PublicAnnouncement, list_display=("title", "published_at", "is_active"))
admin.site.register(HubHeartbeat, list_display=("last_seen", "hub_sent_at"))


class OwnerOnly:
    """Cloud-owner screens: superusers only, and read-only unless a method says otherwise."""

    def has_module_permission(self, request):
        return request.user.is_active and request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return self.has_module_permission(request)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(DeviceToken)
class DeviceTokenAdmin(OwnerOnly, admin.ModelAdmin):
    list_display = ("name", "prefix", "scopes", "is_active", "last_used_at", "last_ip", "created_at")
    list_filter = ("is_active",)
    actions = ["revoke_selected"]

    def get_readonly_fields(self, request, obj=None):
        return [f.name for f in self.model._meta.fields]

    @admin.action(description="Revoke selected devices (cannot be undone)")
    def revoke_selected(self, request, queryset):
        if not request.user.is_superuser:
            return
        count = 0
        for device in queryset.filter(is_active=True):
            device.revoke()
            audit(request.user.get_username(), "device.revoked", target=device.prefix,
                  ip=client_ip(request))
            count += 1
        self.message_user(request, f"Revoked {count} device(s).", messages.SUCCESS)


@admin.register(EnrollmentCode)
class EnrollmentCodeAdmin(OwnerOnly, admin.ModelAdmin):
    list_display = ("note", "grants_staff_admin", "created_at", "expires_at", "used_at", "state")
    fields = ("note", "grants_staff_admin")

    def has_add_permission(self, request):
        return self.has_module_permission(request)

    def get_readonly_fields(self, request, obj=None):
        if obj is None:
            return []
        return ["note", "grants_staff_admin", "created_at", "expires_at", "used_at", "device"]

    def get_fields(self, request, obj=None):
        if obj is None:
            return ["note", "grants_staff_admin"]
        return ["note", "grants_staff_admin", "created_at", "expires_at", "used_at", "device"]

    @admin.display(description="State")
    def state(self, obj):
        if obj.used_at:
            return "used"
        return "expired" if obj.expires_at <= timezone.now() else "waiting"

    def save_model(self, request, obj, form, change):
        if change:
            return
        code = obj.assign_new_code()
        obj.save()
        audit(request.user.get_username(), "enrollment.created", target=obj.pk,
              ip=client_ip(request), grants_staff_admin=obj.grants_staff_admin)
        self.message_user(
            request,
            f"Enrollment code: {code}  (shown once, valid 15 minutes, works for one computer)",
            messages.SUCCESS)


@admin.register(AuditLog)
class AuditLogAdmin(OwnerOnly, admin.ModelAdmin):
    list_display = ("created_at", "actor", "action", "target", "ip")
    list_filter = ("action",)
    search_fields = ("actor", "target", "ip")

    def get_readonly_fields(self, request, obj=None):
        return [f.name for f in self.model._meta.fields]
