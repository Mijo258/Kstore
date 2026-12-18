from django.contrib.admin import AdminSite
from django.contrib.admin.apps import AdminConfig


class WarbaAdminSite(AdminSite):
    site_header = "مصنع وربة - لوحة التحكم"
    site_title = "إدارة مصنع وربة"
    index_title = "لوحة التحكم"

    def index(self, request, extra_context=None):
        from store.admin import TOP_LEVEL_METRIC_KEYS, dashboard_metrics

        metrics = dashboard_metrics(self, request)
        context = {
            key: metrics[key]
            for key in TOP_LEVEL_METRIC_KEYS
            if key in metrics
        }
        context["metrics"] = metrics
        context.update(extra_context or {})
        return super().index(request, extra_context=context)


class WarbaAdminConfig(AdminConfig):
    default_site = "Kstore.admin_site.WarbaAdminSite"
