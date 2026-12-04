from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone


class Booking(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        CONFIRMED = "confirmed", "Confirmed"
        CANCELLED = "cancelled", "Cancelled"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="bookings"
    )
    # PROTECT: a package with booking history cannot be deleted (deactivate it instead).
    package = models.ForeignKey(
        "packages.TourPackage", on_delete=models.PROTECT, related_name="bookings"
    )
    travelers = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    total_price = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    notes = models.TextField(blank=True)
    booked_at = models.DateTimeField(default=timezone.now, editable=False)
    updated_at = models.DateTimeField(auto_now=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-booked_at"]
        constraints = [
            models.CheckConstraint(check=models.Q(travelers__gte=1), name="booking_travelers_gte_1"),
        ]

    def __str__(self):
        return f"{self.reference} – {self.user} → {self.package.title}"

    def get_absolute_url(self):
        return reverse("bookings:detail", kwargs={"pk": self.pk})

    @property
    def reference(self):
        return f"BK-{self.pk:05d}" if self.pk else "BK-NEW"

    @property
    def is_active(self):
        return self.status != self.Status.CANCELLED

    def can_be_cancelled_by(self, user):
        """Customers may cancel until departure; staff may cancel any live booking."""
        if not self.is_active:
            return False
        if user.is_staff:
            return True
        return user == self.user and not self.package.has_started
