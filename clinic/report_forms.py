from datetime import timedelta

from django import forms
from django.utils import timezone

from accounts.forms import StyledFormMixin

MAX_RANGE_DAYS = 366


class DateRangeForm(StyledFormMixin, forms.Form):
    start = forms.DateField(label="From", widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    end = forms.DateField(label="To", widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style()

    def clean(self):
        cleaned = super().clean()
        start, end = cleaned.get("start"), cleaned.get("end")
        if start and end:
            if start > end:
                self.add_error("end", "The end date must be on or after the start date.")
            elif end > timezone.localdate():
                self.add_error("end", "The end date cannot be in the future.")
            elif (end - start) > timedelta(days=MAX_RANGE_DAYS - 1):
                self.add_error("end", f"Choose a range of at most {MAX_RANGE_DAYS} days.")
        return cleaned