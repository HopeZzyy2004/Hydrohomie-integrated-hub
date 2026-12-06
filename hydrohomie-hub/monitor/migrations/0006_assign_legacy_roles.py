from django.conf import settings
from django.db import migrations


def assign_legacy_roles(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    User = apps.get_model(*settings.AUTH_USER_MODEL.split("."))
    groups = {name: Group.objects.get_or_create(name=name)[0]
              for name in ("Viewer", "Operator", "Admin")}
    for user in User.objects.filter(groups__isnull=True):
        role = "Admin" if (user.is_staff or user.is_superuser) else "Operator"
        user.groups.add(groups[role])


class Migration(migrations.Migration):
    dependencies = [
        ("monitor", "0005_auditlog"),
        ("auth", "0012_alter_user_first_name_max_length"),
    ]

    operations = [
        migrations.RunPython(assign_legacy_roles, migrations.RunPython.noop),
    ]