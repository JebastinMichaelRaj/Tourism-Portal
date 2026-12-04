from django.test import TestCase
from django.urls import reverse

from bookings.services import cancel_booking, create_booking
from core.testing import PASSWORD, make_admin, make_customer, make_package

from .models import Review

VALID = {"rating": 5, "title": "Superb", "comment": "Everything was wonderful on this trip."}


class ReviewTests(TestCase):
    def setUp(self):
        self.alice = make_customer("alice")
        self.bob = make_customer("bob")
        self.admin = make_admin()
        self.package = make_package()
        self.booking = create_booking(user=self.alice, package=self.package, travelers=1)
        self.url = reverse("feedback:create", args=[self.package.pk])

    def login(self, user):
        self.client.login(username=user.username, password=PASSWORD)

    def test_booked_customer_can_review_and_review_starts_pending(self):
        self.login(self.alice)
        self.client.post(self.url, VALID)
        review = Review.objects.get(user=self.alice)
        self.assertEqual(review.status, Review.Status.PENDING)

    def test_customer_without_booking_cannot_review(self):
        self.login(self.bob)
        self.client.post(self.url, VALID)
        self.assertFalse(Review.objects.exists())

    def test_cancelled_booking_does_not_qualify(self):
        cancel_booking(self.booking.pk)
        self.login(self.alice)
        self.client.post(self.url, VALID)
        self.assertFalse(Review.objects.exists())

    def test_one_review_per_package(self):
        self.login(self.alice)
        self.client.post(self.url, VALID)
        self.client.post(self.url, VALID)
        self.assertEqual(Review.objects.count(), 1)

    def test_rating_validation(self):
        self.login(self.alice)
        for bad in (0, 6, ""):
            response = self.client.post(self.url, {**VALID, "rating": bad})
            self.assertEqual(response.status_code, 200)
        self.assertFalse(Review.objects.exists())

    def test_admin_cannot_write_reviews(self):
        self.login(self.admin)
        self.assertEqual(self.client.post(self.url, VALID).status_code, 403)

    def test_only_approved_reviews_are_public(self):
        review = Review.objects.create(user=self.alice, package=self.package, rating=4,
                                       title="Hidden until approved", comment="Pending review text here.")
        detail = reverse("packages:detail", args=[self.package.pk])
        self.assertNotContains(self.client.get(detail), "Hidden until approved")
        self.login(self.admin)
        self.client.post(reverse("feedback:moderate", args=[review.pk]), {"action": "approve"})
        self.client.logout()
        response = self.client.get(detail)
        self.assertContains(response, "Hidden until approved")
        self.assertEqual(response.context["package"].review_count, 1)

    def test_rejected_review_hidden(self):
        review = Review.objects.create(user=self.alice, package=self.package, rating=1,
                                       title="Rejected text", comment="Nothing to see here ok.",
                                       status=Review.Status.APPROVED)
        self.login(self.admin)
        self.client.post(reverse("feedback:moderate", args=[review.pk]), {"action": "reject"})
        self.client.logout()
        self.assertNotContains(self.client.get(reverse("packages:detail", args=[self.package.pk])), "Rejected text")

    def test_customer_cannot_moderate_or_view_queue(self):
        review = Review.objects.create(user=self.alice, package=self.package, rating=4,
                                       title="T", comment="A long enough comment.")
        self.login(self.alice)
        self.assertEqual(self.client.post(reverse("feedback:moderate", args=[review.pk]),
                                          {"action": "approve"}).status_code, 403)
        self.assertEqual(self.client.get(reverse("feedback:moderation")).status_code, 403)
        review.refresh_from_db()
        self.assertEqual(review.status, Review.Status.PENDING)

    def test_editing_resets_to_pending_and_only_owner_may_edit(self):
        review = Review.objects.create(user=self.alice, package=self.package, rating=4, title="T",
                                       comment="A long enough comment.", status=Review.Status.APPROVED)
        url = reverse("feedback:update", args=[review.pk])
        self.login(self.bob)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.logout()
        self.login(self.alice)
        self.client.post(url, {**VALID, "rating": 3})
        review.refresh_from_db()
        self.assertEqual((review.rating, review.status), (3, Review.Status.PENDING))

    def test_moderation_queue_lists_pending_for_admin(self):
        Review.objects.create(user=self.alice, package=self.package, rating=4, title="Queue item",
                              comment="A long enough comment.")
        self.login(self.admin)
        response = self.client.get(reverse("feedback:moderation"))
        self.assertContains(response, "Queue item")
