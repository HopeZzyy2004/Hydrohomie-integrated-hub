"""When a resident is deleted, nothing personal may stay behind in help-request or SMS records."""
from django.db.models.signals import pre_delete
from django.dispatch import receiver

from .models import AppAccount, Resident, SMSLog, SosRequest

ERASED = "[erased]"


def scrub_sos(queryset):
    queryset.update(name=ERASED, phone="", emergency_contact="", address="", note="",
                    latitude=0.0, longitude=0.0, account=None)


@receiver(pre_delete, sender=AppAccount)
def scrub_account(sender, instance, **kwargs):
    scrub_sos(SosRequest.objects.filter(account=instance))


@receiver(pre_delete, sender=Resident)
def scrub_resident(sender, instance, **kwargs):
    scrub_sos(SosRequest.objects.filter(account__resident=instance))
    SMSLog.objects.filter(resident=instance).update(phone_number=ERASED)
