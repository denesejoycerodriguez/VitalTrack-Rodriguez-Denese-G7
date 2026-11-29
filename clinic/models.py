from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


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
    date_of_birth = models.DateField()
    is_archived = models.BooleanField(default=False)  # BR-09
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="registered_students",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["last_name", "first_name"]

    def __str__(self):
        return f"{self.last_name}, {self.first_name} ({self.grade_level})"


class HealthProfile(models.Model):
    student = models.OneToOneField(
        Student,
        on_delete=models.CASCADE,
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
        on_delete=models.CASCADE,
        related_name="clinic_visits",
    )  # BR-05 & BR-10
    attended_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="logged_clinic_visits",
    )
    visit_date = models.DateField(default=timezone.localdate)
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