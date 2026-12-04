from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core.testing import PASSWORD, make_admin, make_customer, make_package
from packages.models import TourPackage

from .models import Booking
from .services import BookingError, cancel_booking, confirm_booking, create_booking


class SeatLogicTests(TestCase):
    def setUp(self):
        self.user = make_customer("alice")
        self.package = make_package(seats=10, price="100.00")

    def seats(self):
        return TourPackage.objects.get(pk=self.package.pk).available_seats

    def test_booking_decrements_seats_and_computes_price(self):
        booking = create_booking(user=self.user, package=self.package, travelers=3)
        self.assertEqual(self.seats(), 7)
        self.assertEqual(booking.total_price, 300)
        self.assertEqual(booking.status, Booking.Status.PENDING)

    def test_cannot_overbook(self):
        with self.assertRaises(BookingError):
            create_booking(user=self.user, package=self.package, travelers=11)
        self.assertEqual(self.seats(), 10)
        self.assertEqual(Booking.objects.count(), 0)

    def test_can_book_exact_remaining_capacity_then_sold_out(self):
        create_booking(user=self.user, package=self.package, travelers=10)
        self.assertEqual(self.seats(), 0)
        with self.assertRaises(BookingError):
            create_booking(user=self.user, package=self.package, travelers=1)

    def test_zero_or_negative_travelers_rejected(self):
        for n in (0, -2):
            with self.assertRaises(BookingError):
                create_booking(user=self.user, package=self.package, travelers=n)
        self.assertEqual(self.seats(), 10)

    def test_inactive_and_departed_packages_cannot_be_booked(self):
        inactive = make_package(title="Hidden", is_active=False)
        past = make_package(title="Gone", starts_in=-3)
        for pkg in (inactive, past):
            with self.assertRaises(BookingError):
                create_booking(user=self.user, package=pkg, travelers=1)

    def test_multiple_bookings_accumulate(self):
        create_booking(user=self.user, package=self.package, travelers=4)
        create_booking(user=make_customer("bob"), package=self.package, travelers=5)
        self.assertEqual(self.seats(), 1)


class CancellationTests(TestCase):
    def setUp(self):
        self.user = make_customer("alice")
        self.package = make_package(seats=10)
        self.booking = create_booking(user=self.user, package=self.package, travelers=4)

    def seats(self):
        return TourPackage.objects.get(pk=self.package.pk).available_seats

    def test_cancel_restores_seats(self):
        self.assertEqual(self.seats(), 6)
        cancel_booking(self.booking.pk)
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, Booking.Status.CANCELLED)
        self.assertIsNotNone(self.booking.cancelled_at)
        self.assertEqual(self.seats(), 10)

    def test_cancel_twice_does_not_restore_seats_twice(self):
        cancel_booking(self.booking.pk)
        with self.assertRaises(BookingError):
            cancel_booking(self.booking.pk)
        self.assertEqual(self.seats(), 10)

    def test_confirmed_booking_can_be_cancelled(self):
        confirm_booking(self.booking.pk)
        cancel_booking(self.booking.pk)
        self.assertEqual(self.seats(), 10)

    def test_customer_cannot_cancel_after_departure_but_staff_can(self):
        TourPackage.objects.filter(pk=self.package.pk).update(
            start_date=timezone.localdate() - timedelta(days=2),
            end_date=timezone.localdate() + timedelta(days=2),
        )
        with self.assertRaises(BookingError):
            cancel_booking(self.booking.pk, by_staff=False)
        cancel_booking(self.booking.pk, by_staff=True)
        self.assertEqual(self.seats(), 10)

    def test_only_pending_can_be_confirmed(self):
        confirm_booking(self.booking.pk)
        with self.assertRaises(BookingError):
            confirm_booking(self.booking.pk)

    def test_cancelled_booking_cannot_be_confirmed(self):
        cancel_booking(self.booking.pk)
        with self.assertRaises(BookingError):
            confirm_booking(self.booking.pk)


class BookingViewPermissionTests(TestCase):
    def setUp(self):
        self.alice = make_customer("alice")
        self.bob = make_customer("bob")
        self.admin = make_admin()
        self.package = make_package(seats=5)
        self.booking = create_booking(user=self.alice, package=self.package, travelers=2)
        self.book_url = reverse("bookings:create", args=[self.package.pk])

    def login(self, user):
        self.client.login(username=user.username, password=PASSWORD)

    def seats(self):
        return TourPackage.objects.get(pk=self.package.pk).available_seats

    def test_anonymous_is_redirected_to_login(self):
        for url in (self.book_url, reverse("bookings:my_bookings"), self.booking.get_absolute_url()):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 302)
            self.assertIn(reverse("accounts:login"), response["Location"])

    def test_customer_can_book_via_form(self):
        self.login(self.bob)
        response = self.client.post(self.book_url, {"travelers": 2, "notes": "hi"})
        booking = Booking.objects.get(user=self.bob)
        self.assertRedirects(response, booking.get_absolute_url())
        self.assertEqual(self.seats(), 1)

    def test_form_rejects_more_travelers_than_seats(self):
        self.login(self.bob)
        response = self.client.post(self.book_url, {"travelers": 4})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "seat(s) are available")
        self.assertFalse(Booking.objects.filter(user=self.bob).exists())
        self.assertEqual(self.seats(), 3)

    def test_form_rejects_zero_travelers(self):
        self.login(self.bob)
        response = self.client.post(self.book_url, {"travelers": 0})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Booking.objects.filter(user=self.bob).exists())

    def test_admin_cannot_book(self):
        self.login(self.admin)
        self.assertEqual(self.client.get(self.book_url).status_code, 403)
        self.assertEqual(self.client.post(self.book_url, {"travelers": 1}).status_code, 403)

    def test_sold_out_package_redirects_with_error(self):
        TourPackage.objects.filter(pk=self.package.pk).update(available_seats=0)
        self.login(self.bob)
        response = self.client.get(self.book_url)
        self.assertRedirects(response, self.package.get_absolute_url())

    def test_customer_cannot_view_someone_elses_booking(self):
        self.login(self.bob)
        self.assertEqual(self.client.get(self.booking.get_absolute_url()).status_code, 404)

    def test_owner_and_admin_can_view_booking(self):
        self.login(self.alice)
        self.assertEqual(self.client.get(self.booking.get_absolute_url()).status_code, 200)
        self.client.logout()
        self.login(self.admin)
        self.assertEqual(self.client.get(self.booking.get_absolute_url()).status_code, 200)

    def test_owner_can_cancel_and_seats_return(self):
        self.login(self.alice)
        self.assertEqual(self.seats(), 3)
        self.client.post(reverse("bookings:cancel", args=[self.booking.pk]))
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, Booking.Status.CANCELLED)
        self.assertEqual(self.seats(), 5)

    def test_other_customer_cannot_cancel(self):
        self.login(self.bob)
        response = self.client.post(reverse("bookings:cancel", args=[self.booking.pk]))
        self.assertEqual(response.status_code, 404)
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, Booking.Status.PENDING)

    def test_cancel_requires_post(self):
        self.login(self.alice)
        self.assertEqual(self.client.get(reverse("bookings:cancel", args=[self.booking.pk])).status_code, 405)

    def test_customer_cannot_confirm_but_admin_can(self):
        url = reverse("bookings:confirm", args=[self.booking.pk])
        self.login(self.alice)
        self.assertEqual(self.client.post(url).status_code, 403)
        self.client.logout()
        self.login(self.admin)
        self.client.post(url)
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, Booking.Status.CONFIRMED)

    def test_admin_booking_list_permissions(self):
        url = reverse("bookings:admin_list")
        self.login(self.alice)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.logout()
        self.login(self.admin)
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_my_bookings_only_lists_own(self):
        create_booking(user=self.bob, package=self.package, travelers=1)
        self.login(self.alice)
        response = self.client.get(reverse("bookings:my_bookings"))
        self.assertEqual([b.user for b in response.context["bookings"]], [self.alice])
