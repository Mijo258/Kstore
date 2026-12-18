import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="SiteVisit",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "ip_address",
                    models.GenericIPAddressField(
                        blank=True,
                        help_text=(
                            "Client IP, preferring the first X-Forwarded-For entry."
                        ),
                        null=True,
                    ),
                ),
                ("path", models.CharField(db_index=True, max_length=500)),
                ("method", models.CharField(db_index=True, max_length=10)),
                ("timestamp", models.DateTimeField(auto_now_add=True, db_index=True)),
                ("user_agent", models.TextField(blank=True)),
                (
                    "user",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="site_visits",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "verbose_name": "Site visit",
                "verbose_name_plural": "Site visits",
                "ordering": ("-timestamp",),
                "indexes": [
                    models.Index(
                        fields=["ip_address", "timestamp"],
                        name="sitevisit_ip_time_idx",
                    ),
                    models.Index(
                        fields=["user", "timestamp"],
                        name="sitevisit_user_time_idx",
                    ),
                ],
            },
        ),
    ]
