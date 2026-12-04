"""Booking business rules: all seat inventory changes happen here.

Seat updates use atomic ``UPDATE ... SET available_seats = available_seats ± n``
statements inside a transaction, so concurrent requests cannot oversell a tour.
"""
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from packages.models import TourPackage

from .models import Booking


class BookingError(Exception):
    """A business-rule violation that is safe to show to the user."""


@transaction.atomic
def create_booking(*, user, package, travelers, notes=""):
    """Create a pending booking and decrement the package's available seats."""
    if not isinstance(travelers, int) or travelers < 1:
        raise BookingError("The number of travelers must be at least 1.")

    package = TourPackage.objects.get(pk=package.pk)  # fresh copy
    if not package.is_active:
        raise BookingError("This package is no longer available.")
    if package.has_started:
        raise BookingError("This tour has already departed and can no longer be booked.")

    # Conditional atomic decrement: matches 0 rows if not enough seats remain.
    updated = TourPackage.objects.filter(
        pk=package.pk, available_seats__gte=travelers
    ).update(available_seats=F("available_seats") - travelers)
    if not updated:
        left = package.available_seats
        if left == 0:
            raise BookingError("Sorry, this tour is sold out.")
        raise BookingError(f"Only {left} seat(s) left – please reduce the number of travelers.")

    return Booking.objects.create(
        user=user,
        package=package,
        travelers=travelers,
        total_price=package.price * travelers,
        notes=notes,
        status=Booking.Status.PENDING,
    )


@transaction.atomic
def cancel_booking(booking_id, *, by_staff=False):
    """Cancel a booking and give its seats back to the package."""
    booking = Booking.objects.select_related("package").select_for_update().get(pk=booking_id)
    if booking.status == Booking.Status.CANCELLED:
        raise BookingError("This booking has already been cancelled.")
    if not by_staff and booking.package.has_started:
        raise BookingError("This tour has already departed, so the booking can no longer be cancelled.")

    TourPackage.objects.filter(pk=booking.package_id).update(
        available_seats=F("available_seats") + booking.travelers
    )
    booking.status = Booking.Status.CANCELLED
    booking.cancelled_at = timezone.now()
    booking.save(update_fields=["status", "cancelled_at", "updated_at"])
    return booking


@transaction.atomic
def confirm_booking(booking_id):
    """Move a pending booking to confirmed."""
    booking = Booking.objects.select_for_update().get(pk=booking_id)
    if booking.status != Booking.Status.PENDING:
        raise BookingError(f"Only pending bookings can be confirmed (this one is {booking.status}).")
    booking.status = Booking.Status.CONFIRMED
    booking.save(update_fields=["status", "updated_at"])
    return booking
