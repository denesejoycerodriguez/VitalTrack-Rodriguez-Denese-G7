from django.urls import path

from . import health_views as hv
from . import report_views as rv
from . import views

urlpatterns = [
    # Student Health Profiles
    path("students/", views.StudentListView.as_view(), name="student_list"),
    path("students/add/", views.StudentCreateView.as_view(), name="student_create"),
    path("students/<int:pk>/", views.StudentDetailView.as_view(), name="student_detail"),
    path("students/<int:pk>/edit/", views.StudentUpdateView.as_view(), name="student_edit"),
    path("students/<int:pk>/archive/", views.StudentToggleArchiveView.as_view(), name="student_archive"),
    path("students/<int:pk>/delete/", views.StudentDeleteView.as_view(), name="student_delete"),
    # Clinic Visits
    path("visits/", views.ClinicVisitListView.as_view(), name="visit_list"),
    path("visits/add/", views.ClinicVisitCreateView.as_view(), name="visit_create"),
    path("visits/<int:pk>/edit/", views.ClinicVisitUpdateView.as_view(), name="visit_edit"),
    path("visits/<int:pk>/delete/", views.ClinicVisitDeleteView.as_view(), name="visit_delete"),
    # Medication logs
    path("medications/", hv.MedicationLogListView.as_view(), name="medication_list"),
    path("medications/add/", hv.MedicationLogCreateView.as_view(), name="medication_create"),
    path("medications/<int:pk>/edit/", hv.MedicationLogUpdateView.as_view(), name="medication_edit"),
    path("medications/<int:pk>/delete/", hv.MedicationLogDeleteView.as_view(), name="medication_delete"),
    # Prescriptions
    path("prescriptions/add/", hv.ScheduleCreateView.as_view(), name="schedule_create"),
    path("prescriptions/<int:pk>/edit/", hv.ScheduleUpdateView.as_view(), name="schedule_edit"),
    path("prescriptions/<int:pk>/delete/", hv.ScheduleDeleteView.as_view(), name="schedule_delete"),
    # Immunizations
    path("immunizations/", hv.ImmunizationListView.as_view(), name="immunization_list"),
    path("immunizations/add/", hv.ImmunizationCreateView.as_view(), name="immunization_create"),
    path("immunizations/<int:pk>/edit/", hv.ImmunizationUpdateView.as_view(), name="immunization_edit"),
    path("immunizations/<int:pk>/delete/", hv.ImmunizationDeleteView.as_view(), name="immunization_delete"),
    # Reports (administrator only)
    path("reports/", rv.ReportIndexView.as_view(), name="report_index"),
    path("reports/medication/", rv.MedicationComplianceView.as_view(), name="report_medication"),
    path("reports/immunization/", rv.ImmunizationComplianceView.as_view(), name="report_immunization"),
    path("reports/visits/", rv.VisitTrendsView.as_view(), name="report_visits"),
]