from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect
from django.utils.functional import cached_property
from django.views import View
from django.views.generic import DetailView, FormView, ListView

from core.mixins import AdminRequiredMixin, CustomerRequiredMixin, PaginationMixin
from core.utils import redirect_back
from packages.models import TourPackage

from .forms import BookingForm
from .models import Booking
from .services import BookingError, cancel_booking, confirm_booking, create_booking


class BookingCreateView(CustomerRequiredMixin, FormView):
    template_name = "bookings/booking_form.html"
    form_class = BookingForm

    @cached_property
    def package(self):
        return get_object_or_404(TourPackage.objects.active(), pk=self.kwargs["package_id"])

    def _check_bookable(self):
        if not self.package.is_bookable:
            reason = "sold out" if self.package.available_seats == 0 else "no longer open for booking"
            messages.error(self.request, f"“{self.package.title}” is {reason}.")
            return redirect("packages:detail", pk=self.package.pk)
        return None

    def get(self, request, *args, **kwargs):
        blocked = self._check_bookable()
        return blocked if blocked is not None else super().get(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        blocked = self._check_bookable()
        return blocked if blocked is not None else super().post(request, *args, **kwargs)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["package"] = self.package
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["package"] = self.package
        return context

    def form_valid(self, form):
        try:
            booking = create_booking(
                user=self.request.user,
                package=self.package,
                travelers=form.cleaned_data["travelers"],
                notes=form.cleaned_data["notes"],
            )
        except BookingError as exc:
            form.add_error(None, str(exc))
            return self.form_invalid(form)
        messages.success(
            self.request,
            f"Booking {booking.reference} received for {booking.travelers} traveler(s). "
            "It is pending confirmation.",
        )
        return redirect(booking)


class MyBookingsView(CustomerRequiredMixin, PaginationMixin, ListView):
    template_name = "bookings/booking_list.html"
    context_object_name = "bookings"
    paginate_by = 10

    def get_queryset(self):
        qs = Booking.objects.filter(user=self.request.user).select_related("package")
        status = self.request.GET.get("status")
        if status in Booking.Status.values:
            qs = qs.filter(status=status)
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["status"] = self.request.GET.get("status", "")
        context["statuses"] = Booking.Status.choices
        return context


class _BookingQuerysetMixin:
    """Staff may see every booking; customers only their own (others get a 404)."""

    def get_booking_queryset(self):
        qs = Booking.objects.select_related("package", "user")
        if self.request.user.is_staff:
            return qs
        return qs.filter(user=self.request.user)


class BookingDetailView(LoginRequiredMixin, _BookingQuerysetMixin, DetailView):
    template_name = "bookings/booking_detail.html"
    context_object_name = "booking"

    def get_queryset(self):
        return self.get_booking_queryset()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["can_cancel"] = self.object.can_be_cancelled_by(self.request.user)
        return context


class BookingCancelView(LoginRequiredMixin, _BookingQuerysetMixin, View):
    """POST-only cancellation; seats are returned to the package."""

    def post(self, request, pk):
        booking = get_object_or_404(self.get_booking_queryset(), pk=pk)
        try:
            cancel_booking(booking.pk, by_staff=request.user.is_staff)
        except BookingError as exc:
            messages.error(request, str(exc))
        else:
            messages.success(
                request,
                f"Booking {booking.reference} was cancelled and {booking.travelers} seat(s) were released.",
            )
        return redirect_back(request, booking)


class BookingConfirmView(AdminRequiredMixin, View):
    def post(self, request, pk):
        booking = get_object_or_404(Booking, pk=pk)
        try:
            confirm_booking(booking.pk)
        except BookingError as exc:
            messages.error(request, str(exc))
        else:
            messages.success(request, f"Booking {booking.reference} confirmed.")
        return redirect_back(request, booking)


class AdminBookingListView(AdminRequiredMixin, PaginationMixin, ListView):
    template_name = "bookings/admin_booking_list.html"
    context_object_name = "bookings"
    paginate_by = 15

    def get_queryset(self):
        qs = Booking.objects.select_related("package", "user")
        status = self.request.GET.get("status")
        if status in Booking.Status.values:
            qs = qs.filter(status=status)
        q = self.request.GET.get("q", "").strip()
        if q:
            qs = qs.filter(
                Q(user__username__icontains=q)
                | Q(user__email__icontains=q)
                | Q(user__first_name__icontains=q)
                | Q(user__last_name__icontains=q)
                | Q(package__title__icontains=q)
                | Q(package__destination__icontains=q)
            )
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["status"] = self.request.GET.get("status", "")
        context["q"] = self.request.GET.get("q", "")
        context["statuses"] = Booking.Status.choices
        return context
