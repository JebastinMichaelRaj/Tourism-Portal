from django.contrib import admin

from .models import Review


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("title", "package", "user", "rating", "status", "created_at")
    list_filter = ("status", "rating", "created_at")
    list_editable = ("status",)
    search_fields = ("title", "comment", "user__username", "package__title")
    list_select_related = ("user", "package")
    date_hierarchy = "created_at"
    readonly_fields = ("created_at", "updated_at")
    actions = ["approve", "reject"]

    @admin.action(description="Approve selected reviews")
    def approve(self, request, queryset):
        self.message_user(request, f"{queryset.update(status=Review.Status.APPROVED)} review(s) approved.")

    @admin.action(description="Reject selected reviews")
    def reject(self, request, queryset):
        self.message_user(request, f"{queryset.update(status=Review.Status.REJECTED)} review(s) rejected.")
