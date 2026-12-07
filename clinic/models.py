from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import NON_FIELD_ERRORS, ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone



def validate_not_future(value):
    if value > timezone.localdate():
        raise ValidationError("Date cannot be in the future.")

def validate_not_future_datetime(value):
    if value > timezone.now():
        raise ValidationError("Date and time cannot be in the future.")


UNIT_CHOICES = [
    ("mg", "mg"), ("g", "g"), ("mcg", "mcg"), ("ml", "ml"),
    ("tablet", "tablet(s)"), ("capsule", "capsule(s)"), ("drop", "drop(s)"), ("puff", "puff(s)"),
]

FREQUENCY_CHOICES = [
    ("Once daily", "Once daily"), ("Twice daily", "Twice daily"), ("Three times daily", "Three times daily"),
    ("Every 4 hours", "Every 4 hours"), ("Every 6 hours", "Every 6 hours"), ("Every 8 hours", "Every 8 hours"),
    ("Every 12 hours", "Every 12 hours"), ("As needed", "As needed"),
]

VACCINE_CHOICES = [
    ("BCG", "BCG"), ("Hepatitis B", "Hepatitis B"), ("DPT / Td / Tdap", "DPT / Td / Tdap"),
    ("Polio (OPV / IPV)", "Polio (OPV / IPV)"), ("MMR", "MMR (Measles, Mumps, Rubella)"),
    ("Varicella", "Varicella (Chickenpox)"), ("HPV", "HPV"), ("Influenza", "Influenza"),
    ("COVID-19", "COVID-19"),
]

DOSAGE_VALIDATORS = [MinValueValidator(Decimal("0.01"), message="Dosage must be greater than zero.")]  # BR-04

class Student(models.Model):
    class GradeLevel(models.TextChoices):
        G1 = "Grade 1", "Grade 1"
        G2 = "Grade 2", "Grade 2"
        G3 = "Grade 3", "Grade 3"
        G4 = "Grade 4", "Grade 4"
        G5 = "Grade 5", "Grade 5"
        G6 = "Grade 6", "Grade 6"
        G7 = "Grade 7", "Grade 7"
        G8 = "Grade 8", "Grade 8"
        G9 = "Grade 9", "Grade 9"
        G10 = "Grade 10", "Grade 10"
        G11 = "Grade 11", "Grade 11"
        G12 = "Grade 12", "Grade 12"

    first_name = models.CharField(max_length=50)
    last_name = models.CharField(max_length=50)
    grade_level = models.CharField(max_length=10, choices=GradeLevel.choices)  # BR-12
    date_of_birth = models.DateField(validators=[validate_not_future])
    is_archived = models.BooleanField(default=False)  # BR-09
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,  # a nurse with records cannot be deleted; deactivate instead (BR-15)
        related_name="registered_students",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["last_name", "first_name"]

    def clean(self):
        errors = {}
        if self.date_of_birth and self.grade_level:
            grade = int(self.grade_level.split()[-1])
            today = timezone.localdate()
            dob = self.date_of_birth
            age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
            if not (grade + 3 <= age <= grade + 9):  # typical age is grade + 5 or 6
                errors["date_of_birth"] = (
                    f"A {self.grade_level} student is usually about {grade + 5}-{grade + 6} years old, "
                    f"but this birth date gives age {age}. Check the birth date or grade."
                )
        if self.first_name and self.last_name and self.date_of_birth:
            same = Student.objects.filter(
                first_name__iexact=self.first_name.strip(),
                last_name__iexact=self.last_name.strip(),
                date_of_birth=self.date_of_birth,
            )
            if self.pk:
                same = same.exclude(pk=self.pk)
            if same.exists():
                errors[NON_FIELD_ERRORS] = "A student with this name and date of birth is already registered."
        if errors:
            raise ValidationError(errors)

    def immunization_status(self):
        """BR-13: compliant only if every vaccine required for the grade has a recorded date."""
        required = set(RequiredVaccine.objects.filter(grade_level=self.grade_level).values_list("vaccine_type", flat=True))
        given = {i.vaccine_type for i in self.immunizations.all()}  # uses prefetch when available
        missing = sorted(required - given)
        return {"required": len(required), "missing": missing, "compliant": bool(required) and not missing}

    def __str__(self):
        return f"{self.last_name}, {self.first_name} ({self.grade_level})"


class HealthProfile(models.Model):
    student = models.OneToOneField(
        Student,
        on_delete=models.CASCADE,  # profile cannot exist without its student (BR-02)
        related_name="health_profile",
    )  # BR-02 & BR-10: One health profile per student
    medical_conditions = models.TextField(blank=True)
    allergies = models.TextField(blank=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="updated_health_profiles",
    )
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Health Profile: {self.student}"


class ClinicVisit(models.Model):
    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,  # visits are removed only when an archived student is permanently deleted
        related_name="clinic_visits",
    )  # BR-05 & BR-10
    attended_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="logged_clinic_visits",
    )
    visit_date = models.DateField(default=timezone.localdate, validators=[validate_not_future])
    symptoms = models.TextField()
    treatment_given = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-visit_date", "-created_at"]

    def clean(self):
        if self.visit_date and self.visit_date > timezone.localdate():
            raise ValidationError({"visit_date": "Visit date cannot be in the future (BR-05)."})

    def __str__(self):
        return f"{self.student} — {self.visit_date}"

class MedicationSchedule(models.Model):
    """A prescribed medication for one student (SDD: MEDICATION_SCHEDULES)."""

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="medication_schedules")
    medication_name = models.CharField(max_length=100)
    dosage = models.DecimalField(max_digits=6, decimal_places=2, validators=DOSAGE_VALIDATORS)
    unit = models.CharField(max_length=10, choices=UNIT_CHOICES)
    frequency = models.CharField(max_length=50, choices=FREQUENCY_CHOICES)
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="medication_schedules_created"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-start_date", "medication_name"]
        constraints = [
            models.CheckConstraint(condition=models.Q(dosage__gt=0), name="schedule_dosage_gt_0"),
        ]

    def clean(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValidationError({"end_date": "End date cannot be before the start date."})

    @property
    def is_active(self):
        today = timezone.localdate()
        return self.start_date <= today and (self.end_date is None or self.end_date >= today)

    def __str__(self):
        return f"{self.medication_name} {self.dosage:g} {self.unit}, {self.frequency} ({self.student})"


class MedicationLog(models.Model):
    """One administered dose (SDD: MEDICATION_LOGS)."""

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="medication_logs")  # BR-03
    nurse = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="medication_logs"
    )  # BR-03: the nurse who gave the dose
    schedule = models.ForeignKey(
        MedicationSchedule,
        on_delete=models.SET_NULL,  # deleting a prescription must not erase the doses already given
        null=True,
        blank=True,
        related_name="logs",
    )
    medication_name = models.CharField(max_length=100)
    dosage = models.DecimalField(max_digits=6, decimal_places=2, validators=DOSAGE_VALIDATORS)  # BR-04
    unit = models.CharField(max_length=10, choices=UNIT_CHOICES)
    administered_at = models.DateTimeField(default=timezone.now, validators=[validate_not_future_datetime])
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-administered_at"]
        constraints = [
            models.CheckConstraint(condition=models.Q(dosage__gt=0), name="medlog_dosage_gt_0"),
        ]

    def clean(self):
        errors = {}
        if self.schedule_id and self.student_id and self.schedule.student_id != self.student_id:
            errors["schedule"] = "This prescription belongs to a different student."
        if self.student_id and self.medication_name and self.administered_at:
            minute = self.administered_at.replace(second=0, microsecond=0)
            same = MedicationLog.objects.filter(
                student_id=self.student_id,
                medication_name__iexact=self.medication_name.strip(),
                administered_at__gte=minute,
                administered_at__lt=minute + timedelta(minutes=1),
            )
            if self.pk:
                same = same.exclude(pk=self.pk)
            if same.exists():
                errors[NON_FIELD_ERRORS] = "This dose was already logged for this student at that time."
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f"{self.medication_name} {self.dosage:g} {self.unit} to {self.student}"


class RequiredVaccine(models.Model):
    """Vaccines the school requires for each grade level (SDD: REQUIRED_VACCINES). Managed in Django admin."""

    grade_level = models.CharField(max_length=10, choices=Student.GradeLevel.choices)
    vaccine_type = models.CharField(max_length=100, choices=VACCINE_CHOICES)

    class Meta:
        ordering = ["grade_level", "vaccine_type"]
        constraints = [
            models.UniqueConstraint(fields=["grade_level", "vaccine_type"], name="unique_required_vaccine"),
        ]

    def __str__(self):
        return f"{self.grade_level}: {self.vaccine_type}"


class Immunization(models.Model):
    """A vaccine a student has received (SDD: IMMUNIZATIONS)."""

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="immunizations")
    vaccine_type = models.CharField(max_length=100, choices=VACCINE_CHOICES)  # BR-06
    admin_date = models.DateField(validators=[validate_not_future])  # BR-06
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="immunizations_recorded"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-admin_date", "vaccine_type"]
        constraints = [
            models.UniqueConstraint(
                fields=["student", "vaccine_type", "admin_date"],
                name="unique_immunization_record",
                violation_error_message="This vaccine is already recorded for this student on that date.",
            ),
        ]

    def clean(self):
        if self.student_id and self.admin_date and self.admin_date < self.student.date_of_birth:
            raise ValidationError({"admin_date": "Vaccination date cannot be before the student's birth date."})

    def __str__(self):
        return f"{self.vaccine_type} for {self.student} on {self.admin_date}"
