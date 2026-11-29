from django.contrib import admin

from .models import ClinicVisit, HealthProfile, Student


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ["last_name", "first_name", "grade_level", "is_archived", "created_by", "created_at"]
    list_filter = ["grade_level", "is_archived"]
    search_fields = ["first_name", "last_name"]


@admin.register(HealthProfile)
class HealthProfileAdmin(admin.ModelAdmin):
    list_display = ["student", "updated_by", "updated_at"]
    search_fields = ["student__first_name", "student__last_name", "allergies", "medical_conditions"]


@admin.register(ClinicVisit)
class ClinicVisitAdmin(admin.ModelAdmin):
    list_display = ["student", "visit_date", "attended_by", "created_at"]
    list_filter = ["visit_date"]
    search_fields = ["student__first_name", "student__last_name", "symptoms", "treatment_given"]