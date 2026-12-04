from datetime import datetime
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Avg, Count, Q, Sum
from django.db.models.functions import TruncMonth
from django.shortcuts import redirect
from django.utils import timezone
from django.views.generic import TemplateView

from bookings.models import Booking
from feedback.models import Review
from packages.models import TourPackage

from .mixins import AdminRequiredMixin

User = get_user_model()


class HomeView(TemplateView):
    template_name = "core/home.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        featured = (
            TourPackage.objects.with_ratings().active().upcoming().order_by("start_date", "pk")[:6]
        )
        rating = Review.objects.filter(status=Review.Status.APPROVED).aggregate(
            avg=Avg("rating"), count=Count("id")
        )
        context.update(
            featured=featured,
            top_destinations=TourPackage.objects.active()
            .upcoming()
            .values("destination")
            .annotate(total=Count("id"))
            .order_by("-total", "destination")[:6],
            stats={
                "packages": TourPackage.objects.active().upcoming().count(),
                "customers": User.objects.filter(is_staff=False, is_active=True).count(),
                "avg_rating": rating["avg"],
                "reviews": rating["count"],
            },
        )
        return context


class CustomerDashboardView(LoginRequiredMixin, TemplateView):
    template_name = "core/customer_dashboard.html"

    def get(self, request, *args, **kwargs):
        if request.user.is_staff:
            return redirect("core:admin_dashboard")
        return super().get(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        today = timezone.localdate()
        bookings = Booking.objects.filter(user=user).select_related("package")
        active = bookings.exclude(status=Booking.Status.CANCELLED)

        to_review, seen = [], set()
        for booking in active.exclude(package__reviews__user=user).order_by("-booked_at"):
            if booking.package_id not in seen:
                seen.add(booking.package_id)
                to_review.append(booking)
            if len(to_review) == 5:
                break

        context.update(
            stats={
                "total": bookings.count(),
                "active": active.count(),
                "spent": bookings.filter(status=Booking.Status.CONFIRMED).aggregate(
                    t=Sum("total_price")
                )["t"]
                or Decimal("0"),
                "reviews": Review.objects.filter(user=user).count(),
            },
            upcoming=active.filter(package__start_date__gte=today).order_by("package__start_date")[:5],
            recent=bookings.order_by("-booked_at")[:5],
            to_review=to_review,
            my_reviews=Review.objects.filter(user=user).select_related("package")[:5],
        )
        return context


def _last_months(count, today):
    year, month, months = today.year, today.month, []
    for _ in range(count):
        months.append((year, month))
        month -= 1
        if month == 0:
            month, year = 12, year - 1
    return list(reversed(months))


class AdminDashboardView(AdminRequiredMixin, TemplateView):
    template_name = "core/admin_dashboard.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        today = timezone.localdate()
        Status = Booking.Status
        bookings = Booking.objects.all()
        confirmed = bookings.filter(status=Status.CONFIRMED)

        counts = {row["status"]: row["n"] for row in bookings.values("status").annotate(n=Count("id"))}
        revenue = confirmed.aggregate(t=Sum("total_price"))["t"] or Decimal("0")
        pending_value = (
            bookings.filter(status=Status.PENDING).aggregate(t=Sum("total_price"))["t"] or Decimal("0")
        )
        seats_total = TourPackage.objects.active().aggregate(t=Sum("total_seats"))["t"] or 0
        seats_free = TourPackage.objects.active().aggregate(t=Sum("available_seats"))["t"] or 0

        # Monthly bookings and revenue for the last six months.
        months = _last_months(6, today)
        first_year, first_month = months[0]
        since = timezone.make_aware(datetime(first_year, first_month, 1))
        rows = (
            bookings.filter(booked_at__gte=since)
            .annotate(month=TruncMonth("booked_at"))
            .values("month")
            .annotate(count=Count("id"), revenue=Sum("total_price", filter=Q(status=Status.CONFIRMED)))
        )
        by_month = {(r["month"].year, r["month"].month): r for r in rows}
        monthly = []
        for year, month in months:
            row = by_month.get((year, month))
            monthly.append(
                {
                    "label": datetime(year, month, 1),
                    "count": row["count"] if row else 0,
                    "revenue": (row["revenue"] or Decimal("0")) if row else Decimal("0"),
                }
            )
        max_revenue = max((m["revenue"] for m in monthly), default=Decimal("0"))
        for m in monthly:
            m["percent"] = int(m["revenue"] / max_revenue * 100) if max_revenue else 0

        top_packages = (
            TourPackage.objects.annotate(
                booking_count=Count("bookings", filter=~Q(bookings__status=Status.CANCELLED)),
                revenue=Sum("bookings__total_price", filter=Q(bookings__status=Status.CONFIRMED)),
            )
            .filter(booking_count__gt=0)
            .order_by("-booking_count", "-revenue")[:5]
        )

        context.update(
            totals={
                "packages": TourPackage.objects.count(),
                "active_packages": TourPackage.objects.active().count(),
                "customers": User.objects.filter(is_staff=False).count(),
                "bookings": bookings.count(),
                "revenue": revenue,
                "pending_value": pending_value,
                "pending_reviews": Review.objects.filter(status=Review.Status.PENDING).count(),
                "occupancy": int((seats_total - seats_free) / seats_total * 100) if seats_total else 0,
            },
            status_counts={
                "pending": counts.get(Status.PENDING, 0),
                "confirmed": counts.get(Status.CONFIRMED, 0),
                "cancelled": counts.get(Status.CANCELLED, 0),
            },
            monthly=monthly,
            top_packages=top_packages,
            recent_bookings=bookings.select_related("user", "package").order_by("-booked_at")[:8],
        )
        return context
