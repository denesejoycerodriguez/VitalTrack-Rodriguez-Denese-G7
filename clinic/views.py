from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.views import View
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView

from accounts.models import CustomUser
from .forms import ClinicVisitForm, HealthProfileForm, StudentForm
from .models import ClinicVisit, HealthProfile, Student


# --- Pop-up (modal) helpers -------------------------------------------------

def wants_modal(request):
    """True when the page asked for this view through the pop-up (fetch) loader."""
    return request.headers.get("x-requested-with") == "XMLHttpRequest"


def modal_done(request, url):
    """After a successful save: tell the pop-up where to go, or redirect normally."""
    if wants_modal(request):
        return JsonResponse({"ok": True, "redirect": str(url)})
    return redirect(url)


class ModalResponseMixin:
    """Generic views render a small pop-up template and answer saves with JSON."""

    modal_template = None

    def get_template_names(self):
        if wants_modal(self.request) and self.modal_template:
            return [self.modal_template]
        return super().get_template_names()

    def form_valid(self, form):
        response = super().form_valid(form)
        if wants_modal(self.request):
            return JsonResponse({"ok": True, "redirect": str(self.get_success_url())})
        return response


class QueryStringMixin:
    """Keeps the search filters in the Previous/Next page links."""

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        params = self.request.GET.copy()
        params.pop("page", None)
        ctx["querystring"] = params.urlencode() + "&" if params else ""
        return ctx


class NurseRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """BR-07: Only active School Nurses may create, update, archive, or delete clinic records."""

    def test_func(self):
        return self.request.user.is_active and self.request.user.role == CustomUser.Role.NURSE


class OwnVisitMixin:
    """Nurses may only change clinic visits that they logged themselves."""

    def get_object(self, queryset=None):
        visit = super().get_object(queryset)
        if visit.attended_by_id != self.request.user.id:
            raise PermissionDenied
        return visit


# --- STUDENT HEALTH PROFILES ---

class StudentListView(LoginRequiredMixin, QueryStringMixin, ListView):
    model = Student
    template_name = "clinic/student_list.html"
    context_object_name = "students"
    paginate_by = 10

    def get_queryset(self):
        show_archived = self.request.GET.get("archived") == "1"
        qs = Student.objects.select_related("health_profile", "created_by")
        if not show_archived:
            qs = qs.filter(is_archived=False)  # BR-09

        query = self.request.GET.get("q", "").strip()
        grade = self.request.GET.get("grade", "").strip()
        if query:
            qs = qs.filter(
                Q(first_name__icontains=query)
                | Q(last_name__icontains=query)
                | Q(health_profile__allergies__icontains=query)
                | Q(health_profile__medical_conditions__icontains=query)
            )
        if grade:
            qs = qs.filter(grade_level=grade)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["grades"] = Student.GradeLevel.choices
        ctx["show_archived"] = self.request.GET.get("archived") == "1"
        ctx["query"] = self.request.GET.get("q", "").strip()
        ctx["selected_grade"] = self.request.GET.get("grade", "").strip()
        return ctx


class StudentDetailView(LoginRequiredMixin, DetailView):
    model = Student
    template_name = "clinic/student_detail.html"
    context_object_name = "student"

    def get_queryset(self):
        return Student.objects.select_related("health_profile", "created_by").prefetch_related(
            "clinic_visits__attended_by",
            "immunizations__recorded_by",
            "medication_schedules",
            "medication_logs__nurse",
        )


class StudentFormBase(NurseRequiredMixin, View):
    page_template = "clinic/student_form.html"
    modal_template = "clinic/partials/student_form_modal.html"

    def render_forms(self, request, context):
        template = self.modal_template if wants_modal(request) else self.page_template
        return render(request, template, context)


class StudentCreateView(StudentFormBase):
    def get(self, request):
        return self.render_forms(
            request, {"student_form": StudentForm(), "profile_form": HealthProfileForm(), "is_edit": False}
        )

    def post(self, request):
        student_form = StudentForm(request.POST)
        profile_form = HealthProfileForm(request.POST)
        if student_form.is_valid() and profile_form.is_valid():
            with transaction.atomic():  # student and profile are saved together or not at all
                student = student_form.save(commit=False)
                student.created_by = request.user
                student.save()

                profile = profile_form.save(commit=False)
                profile.student = student
                profile.updated_by = request.user
                profile.save()

            messages.success(request, f"Student health profile for {student.first_name} {student.last_name} created.")
            return modal_done(request, reverse("student_detail", args=[student.pk]))
        return self.render_forms(
            request, {"student_form": student_form, "profile_form": profile_form, "is_edit": False}
        )


class StudentUpdateView(StudentFormBase):
    def get_objects(self, request, pk):
        student = get_object_or_404(Student, pk=pk)
        profile, _ = HealthProfile.objects.get_or_create(student=student, defaults={"updated_by": request.user})
        return student, profile

    def get(self, request, pk):
        student, profile = self.get_objects(request, pk)
        return self.render_forms(
            request,
            {
                "student_form": StudentForm(instance=student),
                "profile_form": HealthProfileForm(instance=profile),
                "student": student,
                "is_edit": True,
            },
        )

    def post(self, request, pk):
        student, profile = self.get_objects(request, pk)
        student_form = StudentForm(request.POST, instance=student)
        profile_form = HealthProfileForm(request.POST, instance=profile)
        if student_form.is_valid() and profile_form.is_valid():
            with transaction.atomic():
                student_form.save()
                prof = profile_form.save(commit=False)
                prof.updated_by = request.user
                prof.save()
            messages.success(request, "Student health profile updated.")
            return modal_done(request, reverse("student_detail", args=[student.pk]))
        return self.render_forms(
            request,
            {"student_form": student_form, "profile_form": profile_form, "student": student, "is_edit": True},
        )


class StudentToggleArchiveView(NurseRequiredMixin, View):
    def get(self, request, pk):
        student = get_object_or_404(Student, pk=pk)
        restoring = student.is_archived
        template = "clinic/partials/confirm_modal.html" if wants_modal(request) else "clinic/student_confirm_archive.html"
        return render(request, template, {
            "object": student,
            "title": "Restore student?" if restoring else "Archive student?",
            "message": (
                f"{student.first_name} {student.last_name} will appear in the active student list again."
                if restoring else
                f"{student.first_name} {student.last_name} will be hidden from the active list. "
                "Their records are kept and you can restore them anytime."
            ),
            "button": "Restore" if restoring else "Archive",
            "button_class": "btn-primary",
        })

    def post(self, request, pk):
        student = get_object_or_404(Student, pk=pk)
        student.is_archived = not student.is_archived
        student.save()
        action = "archived" if student.is_archived else "restored"
        messages.success(request, f"{student.first_name} {student.last_name} has been {action}.")
        return modal_done(request, reverse("student_list"))


class StudentDeleteView(NurseRequiredMixin, View):
    """Permanent delete is only allowed for students that were archived first."""

    def get_student(self, pk):
        return get_object_or_404(Student, pk=pk, is_archived=True)

    def get(self, request, pk):
        student = self.get_student(pk)
        template = "clinic/partials/confirm_modal.html" if wants_modal(request) else "clinic/student_confirm_delete.html"
        return render(request, template, {
            "object": student,
            "title": "Delete student record?",
            "message": (
                f"This permanently deletes {student.first_name} {student.last_name}, their health "
                "profile, and all linked clinic visits. This cannot be undone."
            ),
            "button": "Delete permanently",
            "button_class": "btn-danger",
        })

    def post(self, request, pk):
        self.get_student(pk).delete()
        messages.success(request, "Student record permanently deleted.")
        return modal_done(request, reverse("student_list"))


# --- CLINIC VISITS ---

class ClinicVisitListView(LoginRequiredMixin, QueryStringMixin, ListView):
    model = ClinicVisit
    template_name = "clinic/visit_list.html"
    context_object_name = "visits"
    paginate_by = 10

    def get_queryset(self):
        qs = ClinicVisit.objects.select_related("student", "attended_by")
        query = self.request.GET.get("q", "").strip()
        if query:
            qs = qs.filter(
                Q(student__first_name__icontains=query)
                | Q(student__last_name__icontains=query)
                | Q(symptoms__icontains=query)
                | Q(treatment_given__icontains=query)
            )
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["query"] = self.request.GET.get("q", "").strip()
        return ctx


class ClinicVisitCreateView(NurseRequiredMixin, ModalResponseMixin, SuccessMessageMixin, CreateView):
    model = ClinicVisit
    form_class = ClinicVisitForm
    template_name = "clinic/visit_form.html"
    modal_template = "clinic/partials/visit_form_modal.html"
    success_url = reverse_lazy("visit_list")
    success_message = "Clinic visit logged."

    def get_initial(self):
        initial = super().get_initial()
        student_id = self.request.GET.get("student")
        if student_id:
            initial["student"] = student_id
        return initial

    def form_valid(self, form):
        form.instance.attended_by = self.request.user
        return super().form_valid(form)


class ClinicVisitUpdateView(NurseRequiredMixin, OwnVisitMixin, ModalResponseMixin, SuccessMessageMixin, UpdateView):
    model = ClinicVisit
    form_class = ClinicVisitForm
    template_name = "clinic/visit_form.html"
    modal_template = "clinic/partials/visit_form_modal.html"
    success_url = reverse_lazy("visit_list")
    success_message = "Clinic visit updated."


class ClinicVisitDeleteView(NurseRequiredMixin, OwnVisitMixin, ModalResponseMixin, DeleteView):
    model = ClinicVisit
    template_name = "clinic/visit_confirm_delete.html"
    modal_template = "clinic/partials/confirm_modal.html"
    success_url = reverse_lazy("visit_list")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(
            title="Delete clinic visit?",
            message=f"Remove the visit log for {self.object.student} on {self.object.visit_date:%b %d, %Y}?",
            button="Delete visit",
            button_class="btn-danger",
        )
        return ctx

    def form_valid(self, form):
        messages.success(self.request, "Clinic visit record deleted.")
        return super().form_valid(form)