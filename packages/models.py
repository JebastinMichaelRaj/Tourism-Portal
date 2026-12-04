from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Avg, Count, F, Q
from django.urls import reverse
from django.utils import timezone


class TourPackageQuerySet(models.QuerySet):
    def active(self):
        return self.filter(is_active=True)

    def upcoming(self):
        return self.filter(start_date__gte=timezone.localdate())

    def with_ratings(self):
        """Annotate ``avg_rating`` and ``review_count`` using approved reviews only."""
        approved = Q(reviews__status="approved")
        return self.annotate(
            avg_rating=Avg("reviews__rating", filter=approved),
            review_count=Count("reviews", filter=approved),
        )


class TourPackage(models.Model):
    title = models.CharField(max_length=150)
    destination = models.CharField(max_length=100)
    description = models.TextField()
    duration_days = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    price = models.DecimalField(
        max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    total_seats = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    # Maintained by the booking services (never edited directly by users).
    available_seats = models.PositiveIntegerField(default=0, editable=False)
    start_date = models.DateField()
    end_date = models.DateField()
    image = models.ImageField(upload_to="packages/", blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = TourPackageQuerySet.as_manager()

    class Meta:
        ordering = ["start_date", "title"]
        constraints = [
            models.CheckConstraint(
                check=models.Q(available_seats__lte=F("total_seats")),
                name="pkg_available_lte_total",
            ),
            models.CheckConstraint(
                check=models.Q(end_date__gte=F("start_date")),
                name="pkg_end_gte_start",
            ),
        ]

    def __str__(self):
        return f"{self.title} ({self.destination})"

    def save(self, *args, **kwargs):
        # A brand-new package starts with every seat available.
        if self._state.adding and self.available_seats == 0:
            self.available_seats = self.total_seats
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("packages:detail", kwargs={"pk": self.pk})

    @property
    def seats_booked(self):
        return self.total_seats - self.available_seats

    @property
    def occupancy_percent(self):
        return int(self.seats_booked / self.total_seats * 100) if self.total_seats else 0

    @property
    def has_started(self):
        return self.start_date < timezone.localdate()

    @property
    def is_bookable(self):
        return self.is_active and self.available_seats > 0 and not self.has_started
