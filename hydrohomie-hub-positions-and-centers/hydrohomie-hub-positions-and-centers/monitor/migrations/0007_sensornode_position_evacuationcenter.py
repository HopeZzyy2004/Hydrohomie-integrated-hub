from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('monitor', '0006_assign_legacy_roles'),
    ]

    operations = [
        migrations.AddField(
            model_name='sensornode',
            name='latitude',
            field=models.FloatField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='sensornode',
            name='longitude',
            field=models.FloatField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='sensornode',
            name='road_path',
            field=models.JSONField(blank=True, default=list),
        ),
        migrations.CreateModel(
            name='EvacuationCenter',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=120)),
                ('address', models.CharField(blank=True, max_length=250)),
                ('latitude', models.FloatField()),
                ('longitude', models.FloatField()),
                ('capacity', models.PositiveIntegerField(default=100)),
                ('occupied', models.PositiveIntegerField(default=0)),
                ('is_open', models.BooleanField(default=True)),
                ('phone', models.CharField(blank=True, max_length=30)),
                ('is_public', models.BooleanField(default=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
            ],
            options={
                'ordering': ['name'],
            },
        ),
    ]
