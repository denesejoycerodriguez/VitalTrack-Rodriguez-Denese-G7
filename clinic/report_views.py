"""Administrator-only reports (BR-08)."""
from datetime import timedelta

from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core.paginator import EmptyPage, PageNotAnInteger, Paginator
from django.http import Http404
from django.utils import timezone
from django.views.generic import TemplateView

from accounts.models import CustomUser

from . import reports
from .models import Student
from .report_forms import DateRangeForm


class AdminRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """BR-08: only active Administrators may open the reports (everyone else gets 403)."""

    def test_func(self):
        return self.request.user.is_active and self.request.user.role == CustomUser.Role.ADMIN


class ReportIndexView(AdminRequiredMixin, TemplateView):
    template_name = "clinic/reports/index.html"


class DateRangeReportView(AdminRequiredMixin, TemplateView):
    default_days = 30

    def build(self, start, end):
        raise NotImplementedError

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        today = timezone.localdate()
        defaults = {"start": today - timedelta(days=self.default_days - 1), "end": today}
        if "start" in self.request.GET or "end" in self.request.GET:
            form = DateRangeForm(self.request.GET)
            valid = form.is_valid()
            start, end = (form.cleaned_data["start"], form.cleaned_data["end"]) if valid else (None, None)
        else:
            form, start, end = DateRangeForm(initial=defaults), defaults["start"], defaults["end"]
        ctx.update(form=form, start=start, end=end)
        if start:
            ctx.update(self.build(start, end))
        return ctx


class MedicationComplianceView(DateRangeReportView):
    template_name = "clinic/reports/medication.html"
    default_days = 30

    def build(self, start, end):
        return {"report": reports.medication_compliance(start, end)}


class VisitTrendsView(DateRangeReportView):
    template_name = "clinic/reports/visits.html"
    default_days = 180

    def build(self, start, end):
        return {"report": reports.visit_trends(start, end)}


class ImmunizationComplianceView(AdminRequiredMixin, TemplateView):
    template_name = "clinic/reports/immunization.html"
    per_page = 10

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        grade = self.request.GET.get("grade", "").strip()
        if grade and grade not in dict(Student.GradeLevel.choices):
            grade = ""
        report = reports.immunization_compliance(grade or None)
        paginator = Paginator(report["not_compliant"], self.per_page)
        try:
            page = paginator.page(self.request.GET.get("page", 1))
        except (EmptyPage, PageNotAnInteger):
            raise Http404("No such page")
        params = self.request.GET.copy()
        params.pop("page", None)
        ctx.update(
            report=report, page_obj=page, is_paginated=paginator.num_pages > 1, paginator=paginator,
            grades=Student.GradeLevel.choices, selected_grade=grade,
            querystring=params.urlencode() + "&" if params else "",
        )
        return ctx