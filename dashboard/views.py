from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.shortcuts import redirect
from django.utils import timezone
from django.views import View
from django.views.generic import TemplateView

from accounts.models import CustomUser
from clinic.models import ClinicVisit, Immunization, MedicationLog, Student


class DashboardRedirectView(LoginRequiredMixin, View):
    """Sends each user to the dashboard for their role."""

    def get(self, request, *args, **kwargs):
        if request.user.role == CustomUser.Role.ADMIN:
            return redirect("admin_dashboard")
        return redirect("nurse_dashboard")


class NurseDashboardView(LoginRequiredMixin, UserPassesTestMixin, TemplateView):
    template_name = "dashboard/nurse_dashboard.html"

    def test_func(self):
        return self.request.user.role == CustomUser.Role.NURSE

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        context["active_students"] = Student.objects.filter(is_archived=False).count()
        context["visits_today"] = ClinicVisit.objects.filter(visit_date=timezone.localdate()).count()
        context["my_visits"] = ClinicVisit.objects.filter(attended_by=user).count()
        context["recent_visits"] = ClinicVisit.objects.select_related("student").filter(attended_by=user)[:5]
        context["doses_today"] = MedicationLog.objects.filter(administered_at__date=timezone.localdate()).count()
        context["immunization_total"] = Immunization.objects.count()
        return context


class AdminDashboardView(LoginRequiredMixin, UserPassesTestMixin, TemplateView):
    template_name = "dashboard/admin_dashboard.html"

    def test_func(self):
        return self.request.user.role == CustomUser.Role.ADMIN

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        users = CustomUser.objects
        context["total_users"] = users.count()
        context["nurse_count"] = users.filter(role=CustomUser.Role.NURSE).count()
        context["admin_count"] = users.filter(role=CustomUser.Role.ADMIN).count()
        context["inactive_count"] = users.filter(is_active=False).count()
        context["recent_users"] = users.order_by("-date_joined")[:6]
        context["active_students"] = Student.objects.filter(is_archived=False).count()
        context["visits_this_month"] = ClinicVisit.objects.filter(
            visit_date__year=timezone.localdate().year, visit_date__month=timezone.localdate().month
        ).count()
        context["recent_visits"] = ClinicVisit.objects.select_related("student", "attended_by")[:6]
        context["doses_this_month"] = MedicationLog.objects.filter(
            administered_at__year=timezone.localdate().year, administered_at__month=timezone.localdate().month
        ).count()
        context["immunization_total"] = Immunization.objects.count()
        return context
