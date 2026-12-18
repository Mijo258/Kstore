from django.contrib import admin
from django.db.models import Count
from django.utils import timezone

from analytics.models import SiteVisit


@admin.register(SiteVisit)
class SiteVisitAdmin(admin.ModelAdmin):
    change_list_template = "admin/analytics/sitevisit/change_list.html"
    list_display = ("timestamp", "method", "path", "user", "ip_address", "user_agent")
    list_filter = ("method", "timestamp")
    search_fields = ("path", "ip_address", "user__username", "user__email", "user_agent")
    readonly_fields = (
        "ip_address",
        "user",
        "path",
        "method",
        "timestamp",
        "user_agent",
    )
    date_hierarchy = "timestamp"
    list_per_page = 100
    ordering = ("-timestamp",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        extra_context = extra_context or {}
        extra_context["analytics_stats"] = self._build_statistics()
        return super().changelist_view(request, extra_context=extra_context)

    def _build_statistics(self):
        visits = SiteVisit.objects.all()
        identified_users = (
            visits.filter(user__isnull=False).values("user_id").distinct().count()
        )
        anonymous_ips = (
            visits.filter(user__isnull=True, ip_address__isnull=False)
            .values("ip_address")
            .distinct()
            .count()
        )
        unique_ips = (
            visits.filter(ip_address__isnull=False)
            .values("ip_address")
            .distinct()
            .count()
        )
        most_visited = list(
            visits.values("path")
            .annotate(visits=Count("id"))
            .order_by("-visits", "path")[:8]
        )
        return {
            "total_visits": visits.count(),
            "unique_visitors": identified_users + anonymous_ips,
            "unique_users": identified_users,
            "unique_ips": unique_ips,
            "visits_today": visits.filter(timestamp__date=timezone.localdate()).count(),
            "most_visited": most_visited,
        }
