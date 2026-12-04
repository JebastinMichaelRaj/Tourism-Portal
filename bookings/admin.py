from django.contrib import admin, messages

from .models import Booking
from .services import BookingError, cancel_booking, confirm_booking


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    """Bookings are managed through actions so seat inventory always stays consistent."""

    list_display = ("reference", "user", "package", "travelers", "total_price", "status", "booked_at")
    list_filter = ("status", "booked_at", "package__destination")
    search_fields = ("user__username", "user__email", "package__title", "package__destination")
    date_hierarchy = "booked_at"
    list_select_related = ("user", "package")
    readonly_fields = (
        "user", "package", "travelers", "total_price", "status",
        "notes", "booked_at", "updated_at", "cancelled_at",
    )
    actions = ["confirm_selected", "cancel_selected"]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.action(description="Confirm selected pending bookings")
    def confirm_selected(self, request, queryset):
        done = 0
        for booking in queryset:
            try:
                confirm_booking(booking.pk)
                done += 1
            except BookingError:
                continue
        self.message_user(request, f"{done} booking(s) confirmed.", messages.SUCCESS)

    @admin.action(description="Cancel selected bookings (restores seats)")
    def cancel_selected(self, request, queryset):
        done = 0
        for booking in queryset:
            try:
                cancel_booking(booking.pk, by_staff=True)
                done += 1
            except BookingError:
                continue
        self.message_user(request, f"{done} booking(s) cancelled and seats restored.", messages.SUCCESS)
