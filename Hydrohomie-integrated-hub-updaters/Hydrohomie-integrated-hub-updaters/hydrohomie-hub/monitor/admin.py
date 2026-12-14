from django.contrib import admin

from .models import (
    AppAccount,
    EvacuationCenter,
    SosRequest,
    Alert,
    AlertThreshold,
    Announcement,
    KeywordResponse,
    Resident,
    SensorNode,
    SensorReading,
    SMSLog,
)


@admin.register(SensorNode)
class SensorNodeAdmin(admin.ModelAdmin):
    list_display = ("node_id", "name", "location", "is_active", "last_seen")
    list_filter = ("is_active",)
    search_fields = ("node_id", "name", "location")


@admin.register(SensorReading)
class SensorReadingAdmin(admin.ModelAdmin):
    list_display = ("node", "distance_cm", "float_triggered", "created_at")
    list_filter = ("node", "float_triggered")
    date_hierarchy = "created_at"


@admin.register(AlertThreshold)
class AlertThresholdAdmin(admin.ModelAdmin):
    list_display = ("node", "alert_distance_cm", "cooldown_minutes", "is_active")
    list_filter = ("is_active",)


@admin.register(Alert)
class AlertAdmin(admin.ModelAdmin):
    list_display = (
        "node",
        "status",
        "distance_cm",
        "threshold_cm",
        "created_at",
        "resolved_at",
    )
    list_filter = ("status", "node")
    date_hierarchy = "created_at"


@admin.register(Resident)
class ResidentAdmin(admin.ModelAdmin):
    list_display = ("full_name", "phone_number", "node", "receives_sms")
    list_filter = ("node", "receives_sms")
    exclude = ("phone_hash",)


@admin.register(Announcement)
class AnnouncementAdmin(admin.ModelAdmin):
    list_display = ("title", "created_by", "is_active", "created_at")
    list_filter = ("is_active",)
    search_fields = ("title", "body")


@admin.register(SMSLog)
class SMSLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "direction", "phone_number", "status", "resident")
    list_filter = ("direction", "status")
    search_fields = ("body", "provider_sid")


@admin.register(KeywordResponse)
class KeywordResponseAdmin(admin.ModelAdmin):
    list_display = ("keyword", "is_active")
    list_filter = ("is_active",)


@admin.register(AppAccount)
class AppAccountAdmin(admin.ModelAdmin):
    """Resident phone-app accounts. The password hash is never shown."""
    list_display = ("username", "resident", "is_active", "is_verified", "created_at")
    list_filter = ("is_active", "is_verified")
    search_fields = ("username",)
    exclude = ("password_hash",)
    readonly_fields = ("resident", "created_at")


@admin.register(EvacuationCenter)
class EvacuationCenterAdmin(admin.ModelAdmin):
    list_display = ("name", "capacity", "occupied", "is_open")
    list_filter = ("is_open",)


@admin.register(SosRequest)
class SosRequestAdmin(admin.ModelAdmin):
    list_display = ("created_at", "name", "status")
    list_filter = ("status",)
