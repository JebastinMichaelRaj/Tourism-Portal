import tempfile
from decimal import Decimal

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from bookings.models import Booking
from bookings.services import cancel_booking, confirm_booking, create_booking
from core.testing import PASSWORD, make_admin, make_customer, make_package
from feedback.models import Review
from packages.models import TourPackage


class PublicPageTests(TestCase):
    def test_home_and_list_render_for_anonymous(self):
        make_package()
        self.assertEqual(self.client.get(reverse("core:home")).status_code, 200)
        self.assertEqual(self.client.get(reverse("packages:list")).status_code, 200)

    def test_custom_404_page(self):
        response = self.client.get("/definitely/not/here/")
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "Page not found", status_code=404)

    def test_custom_403_page(self):
        make_customer("alice")
        self.client.login(username="alice", password=PASSWORD)
        response = self.client.get(reverse("core:admin_dashboard"))
        self.assertContains(response, "Access denied", status_code=403)


class DashboardTests(TestCase):
    def setUp(self):
        self.admin = make_admin()
        self.alice = make_customer("alice")
        self.package = make_package(price="200.00", seats=20)

    def test_admin_dashboard_access_control(self):
        url = reverse("core:admin_dashboard")
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.login(username="alice", password=PASSWORD)
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_admin_dashboard_statistics(self):
        confirmed = create_booking(user=self.alice, package=self.package, travelers=2)   # 400
        confirm_booking(confirmed.pk)
        create_booking(user=self.alice, package=self.package, travelers=1)               # 200 pending
        cancelled = create_booking(user=self.alice, package=self.package, travelers=3)   # 600 cancelled
        cancel_booking(cancelled.pk)
        self.client.login(username="boss", password=PASSWORD)
        response = self.client.get(reverse("core:admin_dashboard"))
        self.assertEqual(response.status_code, 200)
        totals = response.context["totals"]
        self.assertEqual(totals["revenue"], Decimal("400.00"))
        self.assertEqual(totals["pending_value"], Decimal("200.00"))
        self.assertEqual(totals["bookings"], 3)
        self.assertEqual(response.context["status_counts"],
                         {"pending": 1, "confirmed": 1, "cancelled": 1})
        self.assertEqual(totals["occupancy"], 15)  # 3 of 20 seats still held
        self.assertEqual(len(response.context["monthly"]), 6)
        self.assertEqual(response.context["monthly"][-1]["count"], 3)

    def test_customer_dashboard_and_admin_redirect(self):
        create_booking(user=self.alice, package=self.package, travelers=1)
        self.client.login(username="alice", password=PASSWORD)
        response = self.client.get(reverse("core:dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["stats"]["total"], 1)
        self.client.logout()
        self.client.login(username="boss", password=PASSWORD)
        self.assertRedirects(self.client.get(reverse("core:dashboard")), reverse("core:admin_dashboard"))


class SeedCommandTests(TestCase):
    def test_seed_runs_and_is_consistent(self):
        with tempfile.TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            call_command("seed_data", verbosity=0)
            self.assertGreaterEqual(TourPackage.objects.count(), 10)
            self.assertGreater(Booking.objects.count(), 0)
            self.assertGreater(Review.objects.count(), 0)
            self.assertTrue(TourPackage.objects.exclude(image="").exists())
            # Inventory invariant: seats held == sum of non-cancelled bookings.
            for pkg in TourPackage.objects.all():
                held = sum(b.travelers for b in pkg.bookings.exclude(status="cancelled"))
                self.assertEqual(pkg.total_seats - pkg.available_seats, held, pkg.title)
            # Re-running is a no-op; --flush reseeds cleanly.
            before = Booking.objects.count()
            call_command("seed_data", verbosity=0)
            self.assertEqual(Booking.objects.count(), before)
            call_command("seed_data", "--flush", "--no-images", verbosity=0)
            self.assertGreater(Booking.objects.count(), 0)
