from django.urls import path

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
]