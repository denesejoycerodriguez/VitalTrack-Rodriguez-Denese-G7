from django import forms
from django.db.models import Q
from django.utils import timezone

from accounts.forms import StyledFormMixin
from .models import Immunization, MedicationLog, MedicationSchedule, Student


def student_label(s):
    return f"{s.last_name}, {s.first_name} ({s.grade_level}, born {s.date_of_birth:%Y-%m-%d})"


class ActiveStudentMixin:
    """BR-09: archived students can't be picked, except the student of the record being edited."""

    def limit_students(self):
        allowed = Q(is_archived=False)
        if self.instance.pk:
            allowed |= Q(pk=self.instance.student_id)
        field = self.fields["student"]
        field.queryset = Student.objects.filter(allowed)
        field.label_from_instance = student_label


class SelectStyleMixin:
    def style_selects(self, *names):
        for name in names:
            self.fields[name].widget.attrs["class"] = "form-select"


class MedicationScheduleForm(StyledFormMixin, ActiveStudentMixin, SelectStyleMixin, forms.ModelForm):
    class Meta:
        model = MedicationSchedule
        fields = ("student", "medication_name", "dosage", "unit", "frequency", "start_date", "end_date")
        widgets = {
            "dosage": forms.NumberInput(attrs={"step": "0.01", "min": "0.01"}),
            "start_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "end_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.limit_students()
        self.style_selects("student", "unit", "frequency")
        self._style()


class MedicationLogForm(StyledFormMixin, ActiveStudentMixin, SelectStyleMixin, forms.ModelForm):
    class Meta:
        model = MedicationLog
        fields = ("student", "schedule", "medication_name", "dosage", "unit", "administered_at")
        widgets = {
            "dosage": forms.NumberInput(attrs={"step": "0.01", "min": "0.01"}),
            "administered_at": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.limit_students()
        today = timezone.localdate()
        usable = Q(end_date__isnull=True) | Q(end_date__gte=today)
        if self.instance.pk and self.instance.schedule_id:
            usable |= Q(pk=self.instance.schedule_id)
        schedules = MedicationSchedule.objects.select_related("student").filter(usable)
        self.fields["schedule"].queryset = schedules
        self.fields["schedule"].label_from_instance = lambda sc: (
            f"{sc.student.last_name}, {sc.student.first_name}: {sc.medication_name} {sc.dosage:g} {sc.unit}, {sc.frequency}"
        )
        self.fields["schedule"].empty_label = "None (one-off dose)"
        self.fields["schedule"].required = False
        self.fields["administered_at"].input_formats = ["%Y-%m-%dT%H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M"]
        if not self.instance.pk:
            self.initial.setdefault("administered_at", timezone.localtime().replace(second=0, microsecond=0))
        self.style_selects("student", "schedule", "unit")
        self._style()


class ImmunizationForm(StyledFormMixin, ActiveStudentMixin, SelectStyleMixin, forms.ModelForm):
    class Meta:
        model = Immunization
        fields = ("student", "vaccine_type", "admin_date")
        widgets = {"admin_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}
        labels = {"admin_date": "Date given"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.limit_students()
        self.style_selects("student", "vaccine_type")
        self._style()