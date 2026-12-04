from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from bookings.services import create_booking
from core.testing import PASSWORD, make_admin, make_customer, make_package

from .models import Profile

User = get_user_model()

REGISTER = {
    "username": "newbie", "first_name": "New", "last_name": "Bie", "email": "newbie@example.com",
    "phone": "+44 7700 900123", "password1": PASSWORD, "password2": PASSWORD,
}


class RegistrationAndProfileTests(TestCase):
    def test_registration_creates_customer_with_profile_and_logs_in(self):
        response = self.client.post(reverse("accounts:register"), REGISTER)
        self.assertRedirects(response, reverse("core:dashboard"))
        user = User.objects.get(username="newbie")
        self.assertFalse(user.is_staff)
        self.assertEqual(user.profile.phone, "+44 7700 900123")
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

    def test_duplicate_email_rejected(self):
        make_customer("alice")
        response = self.client.post(reverse("accounts:register"), {**REGISTER, "email": "ALICE@example.com"})
        self.assertContains(response, "already exists")
        self.assertFalse(User.objects.filter(username="newbie").exists())

    def test_password_mismatch_and_bad_phone_rejected(self):
        response = self.client.post(reverse("accounts:register"),
                                    {**REGISTER, "password2": "different", "phone": "abc"})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="newbie").exists())

    def test_login_and_logout(self):
        make_customer("alice")
        response = self.client.post(reverse("accounts:login"), {"username": "alice", "password": PASSWORD})
        self.assertRedirects(response, reverse("core:dashboard"), fetch_redirect_response=False)
        self.client.post(reverse("accounts:logout"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_bad_login_shows_error(self):
        make_customer("alice")
        response = self.client.post(reverse("accounts:login"), {"username": "alice", "password": "nope"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Please enter a correct")

    def test_profile_update(self):
        make_customer("alice")
        self.client.login(username="alice", password=PASSWORD)
        response = self.client.post(reverse("accounts:profile"), {
            "user-first_name": "Alice", "user-last_name": "Liddell", "user-email": "alice@example.com",
            "profile-phone": "+91 98400 12345", "profile-address": "1 Main St",
            "profile-city": "Chennai", "profile-country": "India", "profile-date_of_birth": "1990-05-01",
        })
        self.assertRedirects(response, reverse("accounts:profile"))
        profile = Profile.objects.get(user__username="alice")
        self.assertEqual((profile.city, profile.user.last_name), ("Chennai", "Liddell"))

    def test_profile_requires_login(self):
        self.assertEqual(self.client.get(reverse("accounts:profile")).status_code, 302)


class CustomerAdminViewTests(TestCase):
    def setUp(self):
        self.admin = make_admin()
        self.alice = make_customer("alice")
        self.package = make_package()
        create_booking(user=self.alice, package=self.package, travelers=2)

    def test_customer_cannot_access_customer_management(self):
        self.client.login(username="alice", password=PASSWORD)
        self.assertEqual(self.client.get(reverse("accounts:customer_list")).status_code, 403)
        self.assertEqual(self.client.get(reverse("accounts:customer_detail", args=[self.alice.pk])).status_code, 403)
        self.assertEqual(self.client.post(reverse("accounts:customer_toggle", args=[self.alice.pk])).status_code, 403)

    def test_admin_lists_customers_with_booking_counts_and_excludes_staff(self):
        self.client.login(username="boss", password=PASSWORD)
        response = self.client.get(reverse("accounts:customer_list"))
        customers = list(response.context["customers"])
        self.assertEqual([c.username for c in customers], ["alice"])
        self.assertEqual(customers[0].booking_count, 1)

    def test_admin_search(self):
        make_customer("zed")
        self.client.login(username="boss", password=PASSWORD)
        response = self.client.get(reverse("accounts:customer_list"), {"q": "zed"})
        self.assertEqual([c.username for c in response.context["customers"]], ["zed"])

    def test_admin_sees_booking_history(self):
        self.client.login(username="boss", password=PASSWORD)
        response = self.client.get(reverse("accounts:customer_detail", args=[self.alice.pk]))
        self.assertContains(response, self.package.title)

    def test_admin_can_deactivate_customer_who_then_cannot_log_in(self):
        self.client.login(username="boss", password=PASSWORD)
        self.client.post(reverse("accounts:customer_toggle", args=[self.alice.pk]))
        self.alice.refresh_from_db()
        self.assertFalse(self.alice.is_active)
        self.client.logout()
        self.assertFalse(self.client.login(username="alice", password=PASSWORD))

    def test_staff_accounts_cannot_be_managed_as_customers(self):
        self.client.login(username="boss", password=PASSWORD)
        self.assertEqual(self.client.get(reverse("accounts:customer_detail", args=[self.admin.pk])).status_code, 404)
