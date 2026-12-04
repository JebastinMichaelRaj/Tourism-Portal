from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from bookings.services import create_booking
from core.testing import PASSWORD, make_admin, make_customer, make_package

from .models import TourPackage


def form_data(**overrides):
    start = timezone.localdate() + timedelta(days=20)
    data = {
        "title": "Lake Escape", "destination": "Como, Italy", "description": "Relaxing lakeside tour.",
        "duration_days": 5, "price": "500.00", "total_seats": 12,
        "start_date": start.isoformat(), "end_date": (start + timedelta(days=4)).isoformat(),
        "is_active": "on",
    }
    data.update(overrides)
    return data


class PackageCrudTests(TestCase):
    def setUp(self):
        self.admin = make_admin()
        self.customer = make_customer()

    def test_admin_creates_package_with_all_seats_available(self):
        self.client.login(username="boss", password=PASSWORD)
        response = self.client.post(reverse("packages:create"), form_data())
        package = TourPackage.objects.get(title="Lake Escape")
        self.assertRedirects(response, package.get_absolute_url())
        self.assertEqual(package.available_seats, 12)

    def test_invalid_dates_rejected(self):
        self.client.login(username="boss", password=PASSWORD)
        start = timezone.localdate() + timedelta(days=20)
        response = self.client.post(
            reverse("packages:create"), form_data(end_date=(start - timedelta(days=2)).isoformat()))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "End date cannot be before")
        self.assertFalse(TourPackage.objects.exists())

    def test_negative_price_rejected(self):
        self.client.login(username="boss", password=PASSWORD)
        response = self.client.post(reverse("packages:create"), form_data(price="-5"))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(TourPackage.objects.exists())

    def test_customer_and_anonymous_cannot_manage_packages(self):
        package = make_package()
        urls = [reverse("packages:create"), reverse("packages:update", args=[package.pk]),
                reverse("packages:delete", args=[package.pk])]
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 302)  # anonymous -> login
        self.client.login(username="alice", password=PASSWORD)
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.post(urls[2]).status_code, 403)
        self.assertTrue(TourPackage.objects.filter(pk=package.pk).exists())

    def test_edit_total_seats_preserves_booked_seats(self):
        package = make_package(seats=10)
        create_booking(user=self.customer, package=package, travelers=4)
        self.client.login(username="boss", password=PASSWORD)
        package.refresh_from_db()
        data = form_data(title=package.title, total_seats=20,
                         start_date=package.start_date.isoformat(), end_date=package.end_date.isoformat())
        self.client.post(reverse("packages:update", args=[package.pk]), data)
        package.refresh_from_db()
        self.assertEqual((package.total_seats, package.available_seats), (20, 16))

    def test_cannot_reduce_total_below_booked(self):
        package = make_package(seats=10)
        create_booking(user=self.customer, package=package, travelers=6)
        self.client.login(username="boss", password=PASSWORD)
        data = form_data(total_seats=5, start_date=package.start_date.isoformat(),
                         end_date=package.end_date.isoformat())
        response = self.client.post(reverse("packages:update", args=[package.pk]), data)
        self.assertContains(response, "already booked")
        package.refresh_from_db()
        self.assertEqual((package.total_seats, package.available_seats), (10, 4))

    def test_delete_package_without_bookings(self):
        package = make_package()
        self.client.login(username="boss", password=PASSWORD)
        self.client.post(reverse("packages:delete", args=[package.pk]))
        self.assertFalse(TourPackage.objects.filter(pk=package.pk).exists())

    def test_delete_blocked_when_bookings_exist(self):
        package = make_package()
        create_booking(user=self.customer, package=package, travelers=1)
        self.client.login(username="boss", password=PASSWORD)
        response = self.client.post(reverse("packages:delete", args=[package.pk]), follow=True)
        self.assertTrue(TourPackage.objects.filter(pk=package.pk).exists())
        self.assertContains(response, "cannot be deleted")

    def test_inactive_package_hidden_from_customers(self):
        package = make_package(is_active=False)
        url = reverse("packages:detail", args=[package.pk])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.login(username="boss", password=PASSWORD)
        self.assertEqual(self.client.get(url).status_code, 200)


class PackageSearchTests(TestCase):
    def setUp(self):
        make_package(title="Paris Classic", destination="Paris", price="1000", starts_in=10)
        make_package(title="Bali Bliss", destination="Bali", price="500", starts_in=40)
        make_package(title="Rome Weekend", destination="Rome", price="250", starts_in=70)
        make_package(title="Past Trip", destination="Paris", price="100", starts_in=-5)
        make_package(title="Hidden", destination="Paris", price="100", is_active=False)

    def titles(self, **params):
        response = self.client.get(reverse("packages:list"), params)
        self.assertEqual(response.status_code, 200)
        return [p.title for p in response.context["packages"]]

    def test_default_lists_active_upcoming_only(self):
        self.assertEqual(self.titles(), ["Paris Classic", "Bali Bliss", "Rome Weekend"])

    def test_filter_by_destination(self):
        self.assertEqual(self.titles(destination="bali"), ["Bali Bliss"])

    def test_filter_by_price_range(self):
        self.assertEqual(self.titles(min_price="200", max_price="600"), ["Bali Bliss", "Rome Weekend"])

    def test_filter_by_date_range(self):
        d1 = (timezone.localdate() + timedelta(days=30)).isoformat()
        d2 = (timezone.localdate() + timedelta(days=50)).isoformat()
        self.assertEqual(self.titles(date_from=d1, date_to=d2), ["Bali Bliss"])

    def test_keyword_and_sort(self):
        self.assertEqual(self.titles(sort="price_asc"), ["Rome Weekend", "Bali Bliss", "Paris Classic"])
        self.assertEqual(self.titles(q="weekend"), ["Rome Weekend"])

    def test_invalid_range_shows_error_and_ignores_filter(self):
        response = self.client.get(reverse("packages:list"), {"min_price": "900", "max_price": "100"})
        self.assertContains(response, "greater than or equal")
        self.assertEqual(len(response.context["packages"]), 3)

    def test_pagination(self):
        for i in range(10):
            make_package(title=f"Extra {i}", starts_in=100 + i)
        response = self.client.get(reverse("packages:list"))
        self.assertEqual(len(response.context["packages"]), 9)
        self.assertTrue(response.context["is_paginated"])
        page2 = self.client.get(reverse("packages:list"), {"page": 2})
        self.assertEqual(page2.status_code, 200)
        self.assertEqual(len(page2.context["packages"]), 4)

    def test_price_decimal_model_value(self):
        self.assertEqual(TourPackage.objects.get(title="Bali Bliss").price, Decimal("500"))
