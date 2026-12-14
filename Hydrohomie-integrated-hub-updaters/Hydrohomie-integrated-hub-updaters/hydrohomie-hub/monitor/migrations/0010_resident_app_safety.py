from django.db import migrations, models


def disable_sms_for_public_app_signups(apps, schema_editor):
    Resident = apps.get_model("monitor", "Resident")
    Resident.objects.filter(app_account__isnull=False).update(receives_sms=False)


class Migration(migrations.Migration):

    dependencies = [
        ("monitor", "0009_encrypt_personal_data"),
    ]

    operations = [
        migrations.AddField(
            model_name="appaccount",
            name="is_verified",
            field=models.BooleanField(
                default=False,
                help_text="Staff confirmed this resident's identity before allowing SOS requests.",
            ),
        ),
        migrations.AlterField(
            model_name="resident",
            name="receives_sms",
            field=models.BooleanField(default=False),
        ),
        migrations.RunPython(disable_sms_for_public_app_signups, migrations.RunPython.noop),
    ]
