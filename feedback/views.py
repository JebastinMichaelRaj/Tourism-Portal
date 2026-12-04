from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import IntegrityError
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils.functional import cached_property
from django.views import View
from django.views.generic import CreateView, DeleteView, ListView, UpdateView

from bookings.models import Booking
from core.mixins import AdminRequiredMixin, CustomerRequiredMixin, PaginationMixin
from core.utils import redirect_back
from packages.models import TourPackage

from .forms import ReviewForm
from .models import Review


class ReviewCreateView(CustomerRequiredMixin, CreateView):
    """Customers may review a package only if they hold a non-cancelled booking for it."""

    form_class = ReviewForm
    template_name = "feedback/review_form.html"

    @cached_property
    def package(self):
        return get_object_or_404(TourPackage, pk=self.kwargs["package_id"])

    def _guard(self):
        user = self.request.user
        existing = Review.objects.filter(user=user, package=self.package).first()
        if existing:
            messages.info(self.request, "You have already reviewed this package – you can edit your review.")
            return redirect("feedback:update", pk=existing.pk)
        booked = (
            Booking.objects.filter(user=user, package=self.package)
            .exclude(status=Booking.Status.CANCELLED)
            .exists()
        )
        if not booked:
            messages.error(self.request, "You can only review packages you have booked.")
            return redirect("packages:detail", pk=self.package.pk)
        return None

    def get(self, request, *args, **kwargs):
        blocked = self._guard()
        return blocked if blocked is not None else super().get(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        blocked = self._guard()
        return blocked if blocked is not None else super().post(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(package=self.package, heading="Review this package")
        return context

    def form_valid(self, form):
        form.instance.user = self.request.user
        form.instance.package = self.package
        form.instance.status = Review.Status.PENDING
        try:
            self.object = form.save()
        except IntegrityError:
            messages.error(self.request, "You have already reviewed this package.")
            return redirect("packages:detail", pk=self.package.pk)
        messages.success(self.request, "Thank you! Your review will appear once an administrator approves it.")
        return redirect("packages:detail", pk=self.package.pk)


class ReviewUpdateView(CustomerRequiredMixin, UpdateView):
    form_class = ReviewForm
    template_name = "feedback/review_form.html"

    def get_queryset(self):
        return Review.objects.filter(user=self.request.user).select_related("package")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(package=self.object.package, heading="Edit your review")
        return context

    def form_valid(self, form):
        form.instance.status = Review.Status.PENDING  # edited reviews are re-moderated
        self.object = form.save()
        messages.success(self.request, "Your review was updated and is awaiting moderation.")
        return redirect("packages:detail", pk=self.object.package_id)


class ReviewDeleteView(LoginRequiredMixin, DeleteView):
    template_name = "feedback/review_confirm_delete.html"
    context_object_name = "review"

    def get_queryset(self):
        qs = Review.objects.select_related("package", "user")
        return qs if self.request.user.is_staff else qs.filter(user=self.request.user)

    def get_success_url(self):
        if self.request.user.is_staff:
            return reverse("feedback:moderation")
        return reverse("packages:detail", kwargs={"pk": self.object.package_id})

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, "The review was deleted.")
        return response


class ModerationListView(AdminRequiredMixin, PaginationMixin, ListView):
    template_name = "feedback/moderation_list.html"
    context_object_name = "reviews"
    paginate_by = 10

    def get_status(self):
        status = self.request.GET.get("status", Review.Status.PENDING)
        return status if status in Review.Status.values or status == "all" else Review.Status.PENDING

    def get_queryset(self):
        qs = Review.objects.select_related("user", "package")
        status = self.get_status()
        if status != "all":
            qs = qs.filter(status=status)
        q = self.request.GET.get("q", "").strip()
        if q:
            qs = qs.filter(
                Q(title__icontains=q) | Q(comment__icontains=q)
                | Q(user__username__icontains=q) | Q(package__title__icontains=q)
            )
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["status"] = self.get_status()
        context["q"] = self.request.GET.get("q", "")
        context["statuses"] = Review.Status.choices
        return context


class ReviewModerateView(AdminRequiredMixin, View):
    """POST-only: approve, reject or reset a review to pending."""

    ACTIONS = {
        "approve": (Review.Status.APPROVED, "approved"),
        "reject": (Review.Status.REJECTED, "rejected"),
        "pending": (Review.Status.PENDING, "moved back to pending"),
    }

    def post(self, request, pk):
        review = get_object_or_404(Review, pk=pk)
        action = request.POST.get("action")
        if action not in self.ACTIONS:
            messages.error(request, "Unknown moderation action.")
        else:
            review.status, label = self.ACTIONS[action]
            review.save(update_fields=["status", "updated_at"])
            messages.success(request, f"Review “{review.title}” {label}.")
        return redirect_back(request, "feedback:moderation")
