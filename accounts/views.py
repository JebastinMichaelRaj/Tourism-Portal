from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import LoginView, PasswordChangeView
from django.contrib.messages.views import SuccessMessageMixin
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import CreateView, DetailView, ListView

from core.mixins import AdminRequiredMixin, PaginationMixin
from core.utils import redirect_back

from .forms import (
    LoginForm,
    PortalPasswordChangeForm,
    ProfileForm,
    RegistrationForm,
    UserUpdateForm,
)
from .models import Profile

User = get_user_model()


class PortalLoginView(LoginView):
    template_name = "accounts/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True


class RegisterView(CreateView):
    form_class = RegistrationForm
    template_name = "accounts/register.html"

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("core:home")
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        response = super().form_valid(form)
        login(self.request, self.object)
        messages.success(self.request, "Welcome aboard! Your account has been created.")
        return response

    def get_success_url(self):
        return reverse_lazy("core:dashboard")


class ProfileView(LoginRequiredMixin, View):
    template_name = "accounts/profile.html"

    def _forms(self, request, data=None):
        profile, _ = Profile.objects.get_or_create(user=request.user)
        return (
            UserUpdateForm(data, instance=request.user, prefix="user"),
            ProfileForm(data, instance=profile, prefix="profile"),
        )

    def get(self, request):
        user_form, profile_form = self._forms(request)
        return render(request, self.template_name, {"user_form": user_form, "profile_form": profile_form})

    def post(self, request):
        user_form, profile_form = self._forms(request, request.POST)
        if user_form.is_valid() and profile_form.is_valid():
            user_form.save()
            profile_form.save()
            messages.success(request, "Your profile has been updated.")
            return redirect("accounts:profile")
        messages.error(request, "Please correct the errors below.")
        return render(request, self.template_name, {"user_form": user_form, "profile_form": profile_form})


class PortalPasswordChangeView(LoginRequiredMixin, SuccessMessageMixin, PasswordChangeView):
    form_class = PortalPasswordChangeForm
    template_name = "accounts/password_change.html"
    success_url = reverse_lazy("accounts:profile")
    success_message = "Your password has been changed."


# ---------------------------------------------------------------- admin area
class CustomerListView(AdminRequiredMixin, PaginationMixin, ListView):
    template_name = "accounts/customer_list.html"
    context_object_name = "customers"
    paginate_by = 10

    def get_queryset(self):
        qs = (
            User.objects.filter(is_staff=False)
            .select_related("profile")
            .annotate(
                booking_count=Count("bookings", distinct=True),
                total_spent=Sum("bookings__total_price", filter=Q(bookings__status="confirmed")),
            )
            .order_by("-date_joined", "pk")
        )
        q = self.request.GET.get("q", "").strip()
        if q:
            qs = qs.filter(
                Q(username__icontains=q)
                | Q(first_name__icontains=q)
                | Q(last_name__icontains=q)
                | Q(email__icontains=q)
            )
        state = self.request.GET.get("state")
        if state == "active":
            qs = qs.filter(is_active=True)
        elif state == "inactive":
            qs = qs.filter(is_active=False)
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["q"] = self.request.GET.get("q", "")
        context["state"] = self.request.GET.get("state", "")
        return context


class CustomerDetailView(AdminRequiredMixin, DetailView):
    template_name = "accounts/customer_detail.html"
    context_object_name = "customer"

    def get_queryset(self):
        return User.objects.filter(is_staff=False).select_related("profile")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        customer = self.object
        bookings = customer.bookings.select_related("package").order_by("-booked_at")
        context["bookings"] = bookings
        context["reviews"] = customer.reviews.select_related("package")
        context["total_spent"] = (
            bookings.filter(status="confirmed").aggregate(t=Sum("total_price"))["t"] or 0
        )
        return context


class CustomerToggleActiveView(AdminRequiredMixin, View):
    """POST-only: activate/deactivate a customer account."""

    def post(self, request, pk):
        customer = get_object_or_404(User, pk=pk, is_staff=False)
        customer.is_active = not customer.is_active
        customer.save(update_fields=["is_active"])
        state = "activated" if customer.is_active else "deactivated"
        messages.success(request, f"Account for {customer.username} {state}.")
        return redirect_back(request, "accounts:customer_list")
