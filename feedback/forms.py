from django import forms

from core.forms import BootstrapFormMixin

from .models import Review

RATING_CHOICES = [
    ("", "Select a rating…"),
    (5, "5 – Excellent"),
    (4, "4 – Very good"),
    (3, "3 – Average"),
    (2, "2 – Poor"),
    (1, "1 – Terrible"),
]


class ReviewForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Review
        fields = ["rating", "title", "comment"]
        widgets = {
            "rating": forms.Select(choices=RATING_CHOICES),
            "comment": forms.Textarea(attrs={"rows": 5}),
        }

    def clean_comment(self):
        comment = self.cleaned_data["comment"].strip()
        if len(comment) < 10:
            raise forms.ValidationError("Please write at least 10 characters.")
        return comment
