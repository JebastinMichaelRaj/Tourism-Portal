from django import forms

from core.forms import BootstrapFormMixin


class BookingForm(BootstrapFormMixin, forms.Form):
    travelers = forms.IntegerField(min_value=1, label="Number of travelers", initial=1)
    notes = forms.CharField(
        required=False,
        max_length=500,
        label="Special requests (optional)",
        widget=forms.Textarea(attrs={"rows": 3}),
    )

    def __init__(self, *args, package, **kwargs):
        super().__init__(*args, **kwargs)
        self.package = package
        self.fields["travelers"].widget.attrs.update(
            {"min": 1, "max": max(package.available_seats, 1)}
        )

    def clean_travelers(self):
        travelers = self.cleaned_data["travelers"]
        if travelers > self.package.available_seats:
            raise forms.ValidationError(
                f"Only {self.package.available_seats} seat(s) are available for this tour."
            )
        return travelers
