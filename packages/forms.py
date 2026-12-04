from django import forms
from django.utils import timezone

from core.forms import BootstrapFormMixin

from .models import TourPackage


class PackageFormBase(forms.ModelForm):
    """Validation shared by the portal form and the Django admin.

    ``available_seats`` is not editable: it is derived as
    ``total_seats - seats already booked`` so edits can never corrupt inventory.
    """

    class Meta:
        model = TourPackage
        fields = [
            "title", "destination", "description", "duration_days", "price",
            "total_seats", "start_date", "end_date", "image", "is_active",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        inst = self.instance
        self._booked = (inst.total_seats - inst.available_seats) if inst.pk else 0

    def clean(self):
        cleaned = super().clean()
        start, end, total = cleaned.get("start_date"), cleaned.get("end_date"), cleaned.get("total_seats")
        if start and end and end < start:
            self.add_error("end_date", "End date cannot be before the start date.")
        if start and not self.instance.pk and start < timezone.localdate():
            self.add_error("start_date", "Start date cannot be in the past.")
        if total is not None:
            if total < self._booked:
                self.add_error(
                    "total_seats",
                    f"{self._booked} seat(s) are already booked, so the total cannot be lower than that.",
                )
            else:
                self.instance.available_seats = total - self._booked
        return cleaned


class PackageForm(BootstrapFormMixin, PackageFormBase):
    class Meta(PackageFormBase.Meta):
        widgets = {
            "description": forms.Textarea(attrs={"rows": 6}),
            "start_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "end_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }


class PackageFilterForm(BootstrapFormMixin, forms.Form):
    SORT_CHOICES = [
        ("date", "Departure date"),
        ("price_asc", "Price: low to high"),
        ("price_desc", "Price: high to low"),
        ("rating", "Top rated"),
        ("newest", "Recently added"),
    ]

    q = forms.CharField(required=False, label="Keyword")
    destination = forms.CharField(required=False)
    min_price = forms.DecimalField(required=False, min_value=0, decimal_places=2, label="Min price")
    max_price = forms.DecimalField(required=False, min_value=0, decimal_places=2, label="Max price")
    date_from = forms.DateField(required=False, label="Departing from",
                                widget=forms.DateInput(attrs={"type": "date"}))
    date_to = forms.DateField(required=False, label="Departing until",
                              widget=forms.DateInput(attrs={"type": "date"}))
    available_only = forms.BooleanField(required=False, label="Only with seats left")
    sort = forms.ChoiceField(required=False, choices=SORT_CHOICES)

    def clean(self):
        cleaned = super().clean()
        lo, hi = cleaned.get("min_price"), cleaned.get("max_price")
        if lo is not None and hi is not None and lo > hi:
            self.add_error("max_price", "Max price must be greater than or equal to min price.")
        d1, d2 = cleaned.get("date_from"), cleaned.get("date_to")
        if d1 and d2 and d1 > d2:
            self.add_error("date_to", "'Departing until' must be on or after 'Departing from'.")
        return cleaned
