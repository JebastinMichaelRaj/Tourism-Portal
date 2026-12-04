from django.contrib import admin
from django.utils.html import format_html

from .forms import PackageFormBase
from .models import TourPackage


@admin.register(TourPackage)
class TourPackageAdmin(admin.ModelAdmin):
    form = PackageFormBase
    list_display = (
        "title", "destination", "start_date", "end_date", "price",
        "seats", "is_active", "thumbnail",
    )
    list_filter = ("is_active", "destination", "start_date")
    search_fields = ("title", "destination", "description")
    date_hierarchy = "start_date"
    list_editable = ("is_active",)
    readonly_fields = ("available_seats", "created_at", "updated_at")
    ordering = ("start_date",)
    actions = ["activate", "deactivate"]

    @admin.display(description="Seats (free / total)")
    def seats(self, obj):
        return f"{obj.available_seats} / {obj.total_seats}"

    @admin.display(description="Image")
    def thumbnail(self, obj):
        if obj.image:
            return format_html('<img src="{}" style="height:36px;border-radius:4px">', obj.image.url)
        return "—"

    @admin.action(description="Activate selected packages")
    def activate(self, request, queryset):
        self.message_user(request, f"{queryset.update(is_active=True)} package(s) activated.")

    @admin.action(description="Deactivate selected packages")
    def deactivate(self, request, queryset):
        self.message_user(request, f"{queryset.update(is_active=False)} package(s) deactivated.")
