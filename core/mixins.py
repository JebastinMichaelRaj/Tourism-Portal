"""Reusable view mixins for role-based access and list helpers."""
from django.contrib.auth.mixins import UserPassesTestMixin


class AdminRequiredMixin(UserPassesTestMixin):
    """Only staff users (portal administrators).

    Anonymous users are redirected to the login page; authenticated users
    without the role receive a 403 response.
    """

    def test_func(self):
        user = self.request.user
        return user.is_authenticated and user.is_staff


class CustomerRequiredMixin(UserPassesTestMixin):
    """Only authenticated, non-staff users (customers)."""

    def test_func(self):
        user = self.request.user
        return user.is_authenticated and not user.is_staff


class PaginationMixin:
    """Adds ``querystring`` (GET params without ``page``) and an elided page range."""

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        params = self.request.GET.copy()
        params.pop("page", None)
        context["querystring"] = params.urlencode()
        page_obj = context.get("page_obj")
        if page_obj is not None:
            context["page_range"] = page_obj.paginator.get_elided_page_range(
                page_obj.number, on_each_side=2, on_ends=1
            )
        return context
