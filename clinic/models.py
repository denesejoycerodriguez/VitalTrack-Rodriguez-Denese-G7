from django.conf import settings
from django.core.exceptions import NON_FIELD_ERRORS, ValidationError
from django.db import models
from django.utils import timezone


def validate_not_future(value):
    if value > timezone.localdate():
        raise ValidationError("Date cannot be in the future.")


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
