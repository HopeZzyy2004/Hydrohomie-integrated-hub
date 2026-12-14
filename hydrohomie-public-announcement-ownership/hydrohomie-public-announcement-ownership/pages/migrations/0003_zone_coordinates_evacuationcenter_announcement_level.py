from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('pages', '0002_devicetoken_enrollmentcode_auditlog_ratelimitbucket'),
    ]

    operations = [
        migrations.AddField(
            model_name='zonestatus',
            name='latitude',
            field=models.FloatField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='zonestatus',
            name='longitude',
            field=models.FloatField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='zonestatus',
            name='road_path',
            field=models.JSONField(blank=True, default=list),
        ),
        migrations.AddField(
            model_name='zonestatus',
            name='prev_level_cm',
            field=models.FloatField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='publicannouncement',
            name='level',
            field=models.CharField(choices=[('info', 'Information'), ('warning', 'Warning'), ('danger', 'Danger')], default='info', max_length=8),
        ),
        migrations.CreateModel(
            name='EvacuationCenter',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('external_id', models.CharField(max_length=64, unique=True)),
                ('name', models.CharField(max_length=120)),
                ('address', models.CharField(blank=True, max_length=250)),
                ('latitude', models.FloatField()),
                ('longitude', models.FloatField()),
                ('capacity', models.PositiveIntegerField(default=100)),
                ('occupied', models.PositiveIntegerField(default=0)),
                ('is_open', models.BooleanField(default=True)),
                ('contact_phone', models.CharField(blank=True, max_length=30)),
                ('updated_at', models.DateTimeField(auto_now=True)),
            ],
            options={
                'ordering': ['name'],
            },
        ),
    ]
