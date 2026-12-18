from django.conf import settings
from django.db import models


class SiteVisit(models.Model):
    """One tracked HTTP request, captured by TrafficAnalyticsMiddleware."""

    ip_address = models.GenericIPAddressField(
        null=True,
        blank=True,
        help_text="Client IP, preferring the first X-Forwarded-For entry.",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="site_visits",
    )
    path = models.CharField(max_length=500, db_index=True)
    method = models.CharField(max_length=10, db_index=True)
    timestamp = models.DateTimeField(auto_now_add=True, db_index=True)
    user_agent = models.TextField(blank=True)

    class Meta:
        ordering = ("-timestamp",)
        verbose_name = "Site visit"
        verbose_name_plural = "Site visits"
        indexes = [
            models.Index(fields=["ip_address", "timestamp"], name="sitevisit_ip_time_idx"),
            models.Index(fields=["user", "timestamp"], name="sitevisit_user_time_idx"),
        ]

    def __str__(self):
        identity = self.user.get_username() if self.user else (self.ip_address or "anonymous")
        return f"{self.method} {self.path} by {identity} at {self.timestamp:%Y-%m-%d %H:%M:%S}"
