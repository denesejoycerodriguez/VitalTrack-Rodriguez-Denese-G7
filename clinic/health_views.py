"""Medication logging, prescriptions and immunization records."""
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.urls import reverse, reverse_lazy
from django.views.generic import CreateView, DeleteView, ListView, UpdateView

from .health_forms import ImmunizationForm, MedicationLogForm, MedicationScheduleForm
from .models import Immunization, MedicationLog, MedicationSchedule
from .views import ModalResponseMixin, NurseRequiredMixin, QueryStringMixin


class OwnerOnlyMixin:
    """Only the nurse who created the record may change it (owner_field names the user column)."""

    owner_field = None

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        if getattr(obj, self.owner_field) != self.request.user.id:
            raise PermissionDenied
        return obj


class StudentInitialMixin:
    """?student=<id> pre-selects the student (used by the buttons on a student's page)."""

    def get_initial(self):
        initial = super().get_initial()
        student_id = self.request.GET.get("student", "")
        if student_id.isdigit():
            initial["student"] = student_id
        return initial


class FormContextMixin:
    """Title, button label and cancel link for the shared pop-up / full-page form templates."""

    title_new = "New record"
    title_edit = "Edit record"
    template_name = "clinic/record_form.html"
    modal_template = "clinic/partials/record_form_modal.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        editing = getattr(self, "object", None) is not None
        ctx["form_title"] = self.title_edit if editing else self.title_new
        ctx["submit_label"] = "Save changes" if editing else "Save"
        ctx["cancel_url"] = self.get_cancel_url()
        return ctx

    def get_cancel_url(self):
        return str(self.get_success_url()) if getattr(self, "object", None) else str(self.success_url)


class ConfirmDeleteMixin:
    """Delete = confirmation first (GET shows it, POST deletes)."""

    template_name = "clinic/record_confirm_delete.html"
    modal_template = "clinic/partials/confirm_modal.html"
    confirm_title = "Delete record?"
    confirm_button = "Delete"
    success_message = "Record deleted."

    def get_confirm_message(self):
        return f"Delete {self.object}?"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(
            title=self.confirm_title,
            message=self.get_confirm_message(),
            button=self.confirm_button,
            button_class="btn-danger",
            cancel_url=str(self.get_success_url()),
        )
        return ctx

    def form_valid(self, form):
        messages.success(self.request, self.success_message)
        return super().form_valid(form)


def student_page(obj):
    return reverse("student_detail", args=[obj.student_id])


# ----------------------------- Medication logs -----------------------------

class MedicationLogListView(LoginRequiredMixin, QueryStringMixin, ListView):
    model = MedicationLog
    template_name = "clinic/medication_list.html"
    context_object_name = "logs"
    paginate_by = 10

    def get_queryset(self):
        qs = MedicationLog.objects.select_related("student", "nurse", "schedule")
        query = self.request.GET.get("q", "").strip()
        if query:
            qs = qs.filter(
                Q(student__first_name__icontains=query)
                | Q(student__last_name__icontains=query)
                | Q(medication_name__icontains=query)
            )
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["query"] = self.request.GET.get("q", "").strip()
        return ctx


class MedicationLogCreateView(
    NurseRequiredMixin, StudentInitialMixin, FormContextMixin, ModalResponseMixin, SuccessMessageMixin, CreateView
):
    model = MedicationLog
    form_class = MedicationLogForm
    success_url = reverse_lazy("medication_list")
    success_message = "Medication dose logged."
    title_new = "Log medication dose"

    def form_valid(self, form):
        form.instance.nurse = self.request.user  # BR-03
        return super().form_valid(form)


class MedicationLogUpdateView(
    NurseRequiredMixin, OwnerOnlyMixin, FormContextMixin, ModalResponseMixin, SuccessMessageMixin, UpdateView
):
    model = MedicationLog
    form_class = MedicationLogForm
    owner_field = "nurse_id"
    success_url = reverse_lazy("medication_list")
    success_message = "Medication log updated."
    title_edit = "Edit medication log"


class MedicationLogDeleteView(NurseRequiredMixin, OwnerOnlyMixin, ConfirmDeleteMixin, ModalResponseMixin, DeleteView):
    model = MedicationLog
    owner_field = "nurse_id"
    success_url = reverse_lazy("medication_list")
    confirm_title = "Delete medication log?"
    confirm_button = "Delete log"
    success_message = "Medication log deleted."

    def get_confirm_message(self):
        return (
            f"Remove the {self.object.medication_name} dose given to {self.object.student} "
            f"on {self.object.administered_at:%b %d, %Y}?"
        )


# ------------------------- Prescriptions (schedules) -------------------------

class ScheduleCreateView(
    NurseRequiredMixin, StudentInitialMixin, FormContextMixin, ModalResponseMixin, SuccessMessageMixin, CreateView
):
    model = MedicationSchedule
    form_class = MedicationScheduleForm
    success_url = reverse_lazy("student_list")
    success_message = "Prescription added."
    title_new = "Add prescription"

    def get_success_url(self):
        return student_page(self.object)

    def form_valid(self, form):
        form.instance.created_by = self.request.user
        return super().form_valid(form)


class ScheduleUpdateView(NurseRequiredMixin, FormContextMixin, ModalResponseMixin, SuccessMessageMixin, UpdateView):
    model = MedicationSchedule
    form_class = MedicationScheduleForm
    success_message = "Prescription updated."
    title_edit = "Edit prescription"

    def get_success_url(self):
        return student_page(self.object)


class ScheduleDeleteView(NurseRequiredMixin, ConfirmDeleteMixin, ModalResponseMixin, DeleteView):
    model = MedicationSchedule
    confirm_title = "Delete prescription?"
    confirm_button = "Delete prescription"
    success_message = "Prescription deleted. Doses already logged were kept."

    def get_success_url(self):
        return student_page(self.object)

    def get_confirm_message(self):
        return f"Delete the {self.object.medication_name} prescription for {self.object.student}? Logged doses are kept."


# ----------------------------- Immunizations -----------------------------

class ImmunizationListView(LoginRequiredMixin, QueryStringMixin, ListView):
    model = Immunization
    template_name = "clinic/immunization_list.html"
    context_object_name = "records"
    paginate_by = 10

    def get_queryset(self):
        qs = Immunization.objects.select_related("student", "recorded_by")
        query = self.request.GET.get("q", "").strip()
        if query:
            qs = qs.filter(
                Q(student__first_name__icontains=query)
                | Q(student__last_name__icontains=query)
                | Q(vaccine_type__icontains=query)
            )
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["query"] = self.request.GET.get("q", "").strip()
        return ctx


class ImmunizationCreateView(
    NurseRequiredMixin, StudentInitialMixin, FormContextMixin, ModalResponseMixin, SuccessMessageMixin, CreateView
):
    model = Immunization
    form_class = ImmunizationForm
    success_url = reverse_lazy("immunization_list")
    success_message = "Immunization recorded."
    title_new = "Record immunization"

    def get_success_url(self):
        return student_page(self.object)

    def form_valid(self, form):
        form.instance.recorded_by = self.request.user
        return super().form_valid(form)


class ImmunizationUpdateView(NurseRequiredMixin, FormContextMixin, ModalResponseMixin, SuccessMessageMixin, UpdateView):
    model = Immunization
    form_class = ImmunizationForm
    success_message = "Immunization record updated."
    title_edit = "Edit immunization"

    def get_success_url(self):
        return student_page(self.object)


class ImmunizationDeleteView(NurseRequiredMixin, ConfirmDeleteMixin, ModalResponseMixin, DeleteView):
    model = Immunization
    confirm_title = "Delete immunization record?"
    confirm_button = "Delete record"
    success_message = "Immunization record deleted."

    def get_success_url(self):
        return student_page(self.object)

    def get_confirm_message(self):
        return f"Remove the {self.object.vaccine_type} record for {self.object.student} ({self.object.admin_date:%b %d, %Y})?"