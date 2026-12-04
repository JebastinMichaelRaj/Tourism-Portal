from django.contrib import messages
from django.contrib.messages.views import SuccessMessageMixin
from django.db.models import F, Q
from django.db.models.deletion import ProtectedError
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView

from bookings.models import Booking
from core.mixins import AdminRequiredMixin, PaginationMixin
from feedback.models import Review

from .forms import PackageFilterForm, PackageForm
from .models import TourPackage


class PackageListView(PaginationMixin, ListView):
    """Public catalogue with search, filtering, sorting and pagination.

    Customers/anonymous visitors see active, upcoming packages; staff see everything.
    """

    template_name = "packages/package_list.html"
    context_object_name = "packages"
    paginate_by = 9

    def get_queryset(self):
        qs = TourPackage.objects.with_ratings()
        if not self.request.user.is_staff:
            qs = qs.active().upcoming()

        self.filter_form = PackageFilterForm(self.request.GET)
        sort = "date"
        if self.filter_form.is_valid():
            cd = self.filter_form.cleaned_data
            if cd.get("q"):
                q = cd["q"]
                qs = qs.filter(
                    Q(title__icontains=q) | Q(destination__icontains=q) | Q(description__icontains=q)
                )
            if cd.get("destination"):
                qs = qs.filter(destination__icontains=cd["destination"])
            if cd.get("min_price") is not None:
                qs = qs.filter(price__gte=cd["min_price"])
            if cd.get("max_price") is not None:
                qs = qs.filter(price__lte=cd["max_price"])
            if cd.get("date_from"):
                qs = qs.filter(start_date__gte=cd["date_from"])
            if cd.get("date_to"):
                qs = qs.filter(start_date__lte=cd["date_to"])
            if cd.get("available_only"):
                qs = qs.filter(available_seats__gt=0)
            sort = cd.get("sort") or "date"

        ordering = {
            "date": ["start_date", "pk"],
            "price_asc": ["price", "pk"],
            "price_desc": ["-price", "pk"],
            "rating": [F("avg_rating").desc(nulls_last=True), "pk"],
            "newest": ["-created_at", "pk"],
        }[sort]
        return qs.order_by(*ordering)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["filter_form"] = self.filter_form
        return context


class PackageDetailView(DetailView):
    template_name = "packages/package_detail.html"
    context_object_name = "package"

    def get_queryset(self):
        qs = TourPackage.objects.with_ratings()
        if not self.request.user.is_staff:
            qs = qs.active()
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        package, user = self.object, self.request.user
        is_customer = user.is_authenticated and not user.is_staff
        user_review, can_review = None, False
        if is_customer:
            user_review = Review.objects.filter(user=user, package=package).first()
            can_review = user_review is None and (
                Booking.objects.filter(user=user, package=package)
                .exclude(status=Booking.Status.CANCELLED)
                .exists()
            )
        context.update(
            reviews=package.reviews.filter(status=Review.Status.APPROVED).select_related("user"),
            can_book=package.is_bookable and not (user.is_authenticated and user.is_staff),
            can_review=can_review,
            user_review=user_review,
            booking_count=package.bookings.count() if user.is_staff else None,
        )
        return context


class PackageCreateView(AdminRequiredMixin, SuccessMessageMixin, CreateView):
    model = TourPackage
    form_class = PackageForm
    template_name = "packages/package_form.html"
    success_message = "Package “%(title)s” was created."

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["heading"] = "Add tour package"
        return context


class PackageUpdateView(AdminRequiredMixin, SuccessMessageMixin, UpdateView):
    model = TourPackage
    form_class = PackageForm
    template_name = "packages/package_form.html"
    success_message = "Package “%(title)s” was updated."

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["heading"] = f"Edit {self.object.title}"
        return context


class PackageDeleteView(AdminRequiredMixin, DeleteView):
    model = TourPackage
    template_name = "packages/package_confirm_delete.html"
    context_object_name = "package"
    success_url = reverse_lazy("packages:list")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["booking_count"] = self.object.bookings.count()
        return context

    def form_valid(self, form):
        title = self.object.title
        try:
            response = super().form_valid(form)
        except ProtectedError:
            messages.error(
                self.request,
                "This package already has bookings and cannot be deleted. "
                "Deactivate it instead to hide it from customers.",
            )
            return redirect("packages:detail", pk=self.object.pk)
        messages.success(self.request, f"Package “{title}” was deleted.")
        return response
