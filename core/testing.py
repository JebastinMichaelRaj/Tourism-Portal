"""Factory helpers shared by the test suites."""
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.utils import timezone

from packages.models import TourPackage

User = get_user_model()
PASSWORD = "Str0ng-Pass!word"


def make_customer(username="alice", **extra):
    return User.objects.create_user(
        username=username, email=f"{username}@example.com", password=PASSWORD, **extra
    )


def make_admin(username="boss"):
    return User.objects.create_user(
        username=username, email=f"{username}@example.com", password=PASSWORD, is_staff=True
    )


def make_package(title="Test Tour", destination="Paris", seats=10, price="100.00",
                 starts_in=10, days=5, **extra):
    start = timezone.localdate() + timedelta(days=starts_in)
    return TourPackage.objects.create(
        title=title,
        destination=destination,
        description="A wonderful trip.",
        duration_days=days,
        price=Decimal(price),
        total_seats=seats,
        start_date=start,
        end_date=start + timedelta(days=days - 1),
        **extra,
    )
