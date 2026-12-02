from django import forms
from django.db.models import Q
from django.utils import timezone

from accounts.forms import StyledFormMixin
from .models import ClinicVisit, HealthProfile, Student


class StudentForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Student
        fields = ("first_name", "last_name", "grade_level", "date_of_birth")
        widgets = {"date_of_birth": forms.DateInput(attrs={"type": "date"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["grade_level"].widget.attrs["class"] = "form-select"
        self._style()

    def clean_date_of_birth(self):
        dob = self.cleaned_data["date_of_birth"]
        if dob > timezone.localdate():
            raise forms.ValidationError("Date of birth cannot be in the future.")
        return dob


class HealthProfileForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = HealthProfile
        fields = ("medical_conditions", "allergies")
        widgets = {
            "medical_conditions": forms.Textarea(
                attrs={"rows": 3, "placeholder": "e.g., Asthma, Type 1 Diabetes (leave blank if none)"}
            ),
            "allergies": forms.Textarea(
                attrs={"rows": 3, "placeholder": "e.g., Peanuts, Penicillin (leave blank if none)"}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style()


class ClinicVisitForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = ClinicVisit
        fields = ("student", "visit_date", "symptoms", "treatment_given")
        widgets = {
            "visit_date": forms.DateInput(attrs={"type": "date"}),
            "symptoms": forms.Textarea(attrs={"rows": 3, "placeholder": "Describe reported symptoms"}),
            "treatment_given": forms.Textarea(attrs={"rows": 3, "placeholder": "Describe treatment or action taken"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # BR-09: archived students are hidden, except the student of the visit being edited
        allowed = Q(is_archived=False)
        if self.instance.pk:
            allowed |= Q(pk=self.instance.student_id)
        self.fields["student"].queryset = Student.objects.filter(allowed)
        # Same-name students must be tell-apart-able: show grade and date of birth
        self.fields["student"].label_from_instance = lambda s: (
            f"{s.last_name}, {s.first_name} ({s.grade_level}, born {s.date_of_birth:%Y-%m-%d})"
        )
        self.fields["student"].widget.attrs["class"] = "form-select"
        self._style()

    def clean_visit_date(self):
        v_date = self.cleaned_data["visit_date"]
        if v_date > timezone.localdate():
            raise forms.ValidationError("Visit date cannot be in the future.")
        return v_date