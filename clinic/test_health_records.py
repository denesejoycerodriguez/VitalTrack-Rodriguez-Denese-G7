"""Medication logs, prescriptions and immunizations: valid input, invalid input, login, roles, ownership, hardening."""
from datetime import timedelta
from decimal import Decimal
from unittest import mock

from django.db import IntegrityError, transaction
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import CustomUser

from .models import (
    HealthProfile, Immunization, MedicationLog, MedicationSchedule, RequiredVaccine, Student,
)

PW = "Str0ng-Pass-9271"
AJAX = {"HTTP_X_REQUESTED_WITH": "XMLHttpRequest"}


def make_user(username, role=CustomUser.Role.NURSE):
    return CustomUser.objects.create_user(username=username, email=f"{username}@school.test", password=PW, role=role)


class Base(TestCase):
    def setUp(self):
        self.nurse = make_user("nina")
        self.nurse2 = make_user("nora")
        self.admin = make_user("adam", CustomUser.Role.ADMIN)
        self.student = Student.objects.create(
            first_name="Ben", last_name="Reyes", grade_level="Grade 5", date_of_birth="2015-04-01", created_by=self.nurse
        )
        HealthProfile.objects.create(student=self.student, updated_by=self.nurse)
        RequiredVaccine.objects.all().delete()  # tests set their own requirements

    def login(self, username="nina"):
        self.client.login(username=username, password=PW)

    def log(self, by=None, **kw):
        data = dict(student=self.student, nurse=by or self.nurse, medication_name="Paracetamol",
                    dosage=Decimal("500"), unit="mg", administered_at=timezone.now() - timedelta(hours=1))
        data.update(kw)
        return MedicationLog.objects.create(**data)

    def log_data(self, **kw):
        local = timezone.localtime() - timedelta(hours=1)
        data = {"student": self.student.pk, "schedule": "", "medication_name": "Paracetamol", "dosage": "500",
                "unit": "mg", "administered_at": local.strftime("%Y-%m-%dT%H:%M")}
        data.update(kw)
        return data

    def schedule(self, **kw):
        data = dict(student=self.student, medication_name="Salbutamol", dosage=Decimal("2"), unit="puff",
                    frequency="Twice daily", start_date=timezone.localdate() - timedelta(days=5), created_by=self.nurse)
        data.update(kw)
        return MedicationSchedule.objects.create(**data)

    def schedule_data(self, **kw):
        data = {"student": self.student.pk, "medication_name": "Salbutamol", "dosage": "2", "unit": "puff",
                "frequency": "Twice daily", "start_date": timezone.localdate(), "end_date": ""}
        data.update(kw)
        return data

    def imm_data(self, **kw):
        data = {"student": self.student.pk, "vaccine_type": "MMR", "admin_date": timezone.localdate() - timedelta(days=30)}
        data.update(kw)
        return data


# ------------------------------ Medication logs ------------------------------

class MedicationLogTests(Base):
    def test_login_required(self):
        for name in ("medication_list", "medication_create", "schedule_create", "immunization_list", "immunization_create"):
            url = reverse(name)
            self.assertRedirects(self.client.get(url), f"{reverse('login')}?next={url}", msg_prefix=name)

    def test_create_valid_dose_links_the_nurse(self):
        self.login()
        r = self.client.post(reverse("medication_create"), self.log_data(), follow=True)
        self.assertRedirects(r, reverse("medication_list"))
        self.assertContains(r, "Medication dose logged")
        log = MedicationLog.objects.get()
        self.assertEqual(log.nurse, self.nurse)  # BR-03
        self.assertEqual(log.dosage, Decimal("500"))

    def test_dosage_must_be_greater_than_zero(self):  # BR-04
        self.login()
        for bad in ("0", "-5", "abc"):
            r = self.client.post(reverse("medication_create"), self.log_data(dosage=bad))
            self.assertEqual(r.status_code, 200, bad)
        self.assertEqual(MedicationLog.objects.count(), 0)
        self.assertContains(self.client.post(reverse("medication_create"), self.log_data(dosage="0")), "greater than zero")

    def test_database_also_rejects_zero_dosage(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.log(dosage=Decimal("0"))

    def test_future_time_rejected(self):
        self.login()
        future = (timezone.localtime() + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M")
        r = self.client.post(reverse("medication_create"), self.log_data(administered_at=future))
        self.assertContains(r, "cannot be in the future")
        self.assertEqual(MedicationLog.objects.count(), 0)

    def test_required_fields_and_bad_choices(self):
        self.login()
        self.assertContains(self.client.post(reverse("medication_create"), {}), "This field is required")
        self.assertContains(self.client.post(reverse("medication_create"), self.log_data(unit="barrels")), "Select a valid choice")

    def test_double_submission_is_rejected(self):
        self.login()
        data = self.log_data()
        self.client.post(reverse("medication_create"), data)
        r = self.client.post(reverse("medication_create"), data)
        self.assertContains(r, "already logged")
        self.assertEqual(MedicationLog.objects.count(), 1)

    def test_schedule_must_belong_to_the_same_student(self):
        other = Student.objects.create(first_name="Mia", last_name="Cruz", grade_level="Grade 5",
                                       date_of_birth="2015-05-05", created_by=self.nurse)
        sc = self.schedule(student=other)
        self.login()
        r = self.client.post(reverse("medication_create"), self.log_data(schedule=sc.pk))
        self.assertContains(r, "belongs to a different student")
        self.assertEqual(MedicationLog.objects.count(), 0)
        sc2 = self.schedule()
        self.assertEqual(self.client.post(reverse("medication_create"), self.log_data(schedule=sc2.pk)).status_code, 302)

    def test_archived_student_not_selectable(self):  # BR-09
        self.student.is_archived = True
        self.student.save()
        self.login()
        self.assertContains(self.client.post(reverse("medication_create"), self.log_data()), "Select a valid choice")

    def test_admin_can_read_but_not_write(self):  # BR-07
        log = self.log()
        self.login("adam")
        self.assertContains(self.client.get(reverse("medication_list")), "Paracetamol")
        self.assertEqual(self.client.get(reverse("medication_create")).status_code, 403)
        self.assertEqual(self.client.post(reverse("medication_create"), self.log_data()).status_code, 403)
        self.assertEqual(self.client.get(reverse("medication_edit", args=[log.pk])).status_code, 403)
        self.assertEqual(MedicationLog.objects.count(), 1)

    def test_only_the_nurse_who_gave_the_dose_can_change_it(self):
        log = self.log()
        self.login("nora")
        self.assertEqual(self.client.get(reverse("medication_edit", args=[log.pk])).status_code, 403)
        self.assertEqual(self.client.post(reverse("medication_delete", args=[log.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("medication_edit", args=[log.pk]), **AJAX).status_code, 403)
        self.client.logout()
        self.login("nina")
        r = self.client.post(reverse("medication_edit", args=[log.pk]), self.log_data(medication_name="Ibuprofen"))
        self.assertRedirects(r, reverse("medication_list"))
        log.refresh_from_db()
        self.assertEqual(log.medication_name, "Ibuprofen")
        self.client.post(reverse("medication_delete", args=[log.pk]))
        self.assertEqual(MedicationLog.objects.count(), 0)

    def test_get_never_deletes(self):
        log = self.log()
        self.login()
        self.assertEqual(self.client.get(reverse("medication_delete", args=[log.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("medication_delete", args=[log.pk]), **AJAX).status_code, 200)
        self.assertEqual(MedicationLog.objects.count(), 1)

    def test_search_pagination_and_edit_form_prefilled(self):
        for i in range(11):
            self.log(medication_name=f"Drug{i:02d}", administered_at=timezone.now() - timedelta(hours=i + 2))
        self.login()
        self.assertEqual(len(self.client.get(reverse("medication_list")).context["logs"]), 10)
        self.assertEqual(len(self.client.get(reverse("medication_list"), {"page": 2}).context["logs"]), 1)
        self.assertEqual(self.client.get(reverse("medication_list"), {"page": 99}).status_code, 404)
        self.assertEqual(len(self.client.get(reverse("medication_list"), {"q": "Drug03"}).context["logs"]), 1)
        log = MedicationLog.objects.first()
        r = self.client.get(reverse("medication_edit", args=[log.pk]), **AJAX)
        self.assertContains(r, 'name="administered_at"')
        self.assertContains(r, 'type="datetime-local"')
        self.assertContains(r, f'value="{timezone.localtime(log.administered_at):%Y-%m-%dT%H:%M}"')


# -------------------------------- Prescriptions --------------------------------

class ScheduleTests(Base):
    def test_create_update_delete(self):
        self.login()
        r = self.client.post(reverse("schedule_create"), self.schedule_data())
        sc = MedicationSchedule.objects.get()
        self.assertRedirects(r, reverse("student_detail", args=[self.student.pk]))
        self.assertEqual(sc.created_by, self.nurse)
        r = self.client.post(reverse("schedule_edit", args=[sc.pk]), self.schedule_data(medication_name="Cetirizine"))
        self.assertRedirects(r, reverse("student_detail", args=[self.student.pk]))
        sc.refresh_from_db()
        self.assertEqual(sc.medication_name, "Cetirizine")
        self.client.post(reverse("schedule_delete", args=[sc.pk]))
        self.assertFalse(MedicationSchedule.objects.exists())

    def test_validation(self):
        self.login()
        today = timezone.localdate()
        bad = self.client.post(reverse("schedule_create"), self.schedule_data(end_date=today - timedelta(days=3)))
        self.assertContains(bad, "End date cannot be before the start date")
        self.assertContains(self.client.post(reverse("schedule_create"), self.schedule_data(dosage="-1")), "greater than zero")
        self.assertContains(self.client.post(reverse("schedule_create"), self.schedule_data(frequency="Whenever")), "Select a valid choice")
        self.assertEqual(MedicationSchedule.objects.count(), 0)

    def test_deleting_a_prescription_keeps_the_logged_doses(self):
        sc = self.schedule()
        log = self.log(schedule=sc)
        self.login()
        self.client.post(reverse("schedule_delete", args=[sc.pk]))
        log.refresh_from_db()
        self.assertIsNone(log.schedule)

    def test_admin_cannot_change_prescriptions(self):
        sc = self.schedule()
        self.login("adam")
        self.assertEqual(self.client.get(reverse("schedule_create")).status_code, 403)
        self.assertEqual(self.client.post(reverse("schedule_edit", args=[sc.pk]), self.schedule_data()).status_code, 403)
        self.assertEqual(self.client.post(reverse("schedule_delete", args=[sc.pk])).status_code, 403)
        self.assertEqual(MedicationSchedule.objects.count(), 1)


# --------------------------------- Immunizations ---------------------------------

class ImmunizationTests(Base):
    def test_record_valid_immunization(self):
        self.login()
        r = self.client.post(reverse("immunization_create"), self.imm_data(), follow=True)
        self.assertRedirects(r, reverse("student_detail", args=[self.student.pk]))
        self.assertContains(r, "Immunization recorded")
        imm = Immunization.objects.get()
        self.assertEqual(imm.recorded_by, self.nurse)

    def test_validation(self):  # BR-06
        self.login()
        tomorrow = timezone.localdate() + timedelta(days=1)
        self.assertContains(self.client.post(reverse("immunization_create"), self.imm_data(admin_date=tomorrow)), "cannot be in the future")
        before_birth = self.client.post(reverse("immunization_create"), self.imm_data(admin_date="2014-01-01"))
        self.assertContains(before_birth, "before the student")
        self.assertContains(self.client.post(reverse("immunization_create"), self.imm_data(vaccine_type="Magic")), "Select a valid choice")
        self.assertContains(self.client.post(reverse("immunization_create"), {}), "This field is required")
        self.assertEqual(Immunization.objects.count(), 0)

    def test_duplicate_record_rejected(self):
        self.login()
        self.client.post(reverse("immunization_create"), self.imm_data())
        r = self.client.post(reverse("immunization_create"), self.imm_data())
        self.assertContains(r, "already recorded")
        self.assertEqual(Immunization.objects.count(), 1)

    def test_status_is_compliant_only_when_all_required_vaccines_are_recorded(self):  # BR-13
        for v in ("MMR", "BCG"):
            RequiredVaccine.objects.create(grade_level="Grade 5", vaccine_type=v)
        self.assertEqual(self.student.immunization_status()["missing"], ["BCG", "MMR"])
        Immunization.objects.create(student=self.student, vaccine_type="MMR", admin_date="2024-01-01", recorded_by=self.nurse)
        status = Student.objects.get(pk=self.student.pk).immunization_status()
        self.assertFalse(status["compliant"])
        self.assertEqual(status["missing"], ["BCG"])
        Immunization.objects.create(student=self.student, vaccine_type="BCG", admin_date="2024-02-01", recorded_by=self.nurse)
        self.assertTrue(Student.objects.get(pk=self.student.pk).immunization_status()["compliant"])

    def test_student_page_shows_status_and_records(self):
        RequiredVaccine.objects.create(grade_level="Grade 5", vaccine_type="MMR")
        self.login()
        self.assertContains(self.client.get(reverse("student_detail", args=[self.student.pk])), "Missing 1 of 1")
        Immunization.objects.create(student=self.student, vaccine_type="MMR", admin_date="2024-01-01", recorded_by=self.nurse)
        self.assertContains(self.client.get(reverse("student_detail", args=[self.student.pk])), "Up to date")

    def test_admin_read_only_and_nurses_can_correct_records(self):
        imm = Immunization.objects.create(student=self.student, vaccine_type="MMR", admin_date="2024-01-01", recorded_by=self.nurse)
        self.login("adam")
        self.assertContains(self.client.get(reverse("immunization_list")), "MMR")
        self.assertEqual(self.client.get(reverse("immunization_create")).status_code, 403)
        self.assertEqual(self.client.post(reverse("immunization_edit", args=[imm.pk]), self.imm_data()).status_code, 403)
        self.assertEqual(self.client.post(reverse("immunization_delete", args=[imm.pk])).status_code, 403)
        self.client.logout()
        self.login("nora")  # shared clinic record: any nurse may correct it
        r = self.client.post(reverse("immunization_edit", args=[imm.pk]), self.imm_data(vaccine_type="BCG"))
        self.assertRedirects(r, reverse("student_detail", args=[self.student.pk]))
        imm.refresh_from_db()
        self.assertEqual(imm.vaccine_type, "BCG")
        self.client.post(reverse("immunization_delete", args=[imm.pk]))
        self.assertFalse(Immunization.objects.exists())

    def test_search_and_pagination(self):
        for i, v in enumerate(["BCG", "Hepatitis B", "MMR", "HPV", "Influenza", "COVID-19", "Varicella", "Polio (OPV / IPV)", "DPT / Td / Tdap"]):
            for j in range(2):
                Immunization.objects.create(student=self.student, vaccine_type=v, recorded_by=self.nurse,
                                            admin_date=timezone.localdate() - timedelta(days=10 + i * 3 + j))
        self.login()
        self.assertEqual(len(self.client.get(reverse("immunization_list")).context["records"]), 10)
        self.assertEqual(len(self.client.get(reverse("immunization_list"), {"q": "MMR"}).context["records"]), 2)
        self.assertEqual(self.client.get(reverse("immunization_list"), {"page": "x"}).status_code, 404)


# ---------------------------------- Hardening ----------------------------------

class HardeningTests(Base):
    def test_missing_ids_return_404(self):
        self.login()
        for name in ("medication_edit", "medication_delete", "schedule_edit", "schedule_delete",
                     "immunization_edit", "immunization_delete"):
            self.assertEqual(self.client.get(reverse(name, args=[9999])).status_code, 404, name)

    def test_csrf_enforced_on_every_new_post(self):
        log, sc = self.log(), self.schedule()
        imm = Immunization.objects.create(student=self.student, vaccine_type="MMR", admin_date="2024-01-01", recorded_by=self.nurse)
        strict = Client(enforce_csrf_checks=True)
        strict.login(username="nina", password=PW)
        for name, args in (("medication_create", []), ("medication_delete", [log.pk]), ("schedule_create", []),
                           ("schedule_delete", [sc.pk]), ("immunization_create", []), ("immunization_delete", [imm.pk])):
            self.assertEqual(strict.post(reverse(name, args=args), {}).status_code, 403, name)
        self.assertEqual((MedicationLog.objects.count(), MedicationSchedule.objects.count(), Immunization.objects.count()), (1, 1, 1))

    def test_popups_are_fragments_and_saves_return_json(self):
        self.login()
        r = self.client.get(reverse("immunization_create") + f"?student={self.student.pk}", **AJAX)
        self.assertContains(r, "modal-header")
        self.assertNotContains(r, "<html")
        self.assertContains(r, f'value="{self.student.pk}" selected')
        r = self.client.post(reverse("immunization_create"), self.imm_data(), **AJAX)
        self.assertEqual(r.json(), {"ok": True, "redirect": reverse("student_detail", args=[self.student.pk])})
        r = self.client.post(reverse("medication_create"), {"student": ""}, **AJAX)
        self.assertEqual(r["Content-Type"].split(";")[0], "text/html")
        self.assertContains(r, "This field is required")

    def test_full_pages_work_without_javascript(self):
        log, sc = self.log(), self.schedule()
        imm = Immunization.objects.create(student=self.student, vaccine_type="MMR", admin_date="2024-01-01", recorded_by=self.nurse)
        self.login()
        for name, args in (("medication_create", []), ("medication_edit", [log.pk]), ("medication_delete", [log.pk]),
                           ("schedule_create", []), ("schedule_edit", [sc.pk]), ("schedule_delete", [sc.pk]),
                           ("immunization_create", []), ("immunization_edit", [imm.pk]), ("immunization_delete", [imm.pk])):
            self.assertEqual(self.client.get(reverse(name, args=args)).status_code, 200, name)

    def test_unexpected_error_shows_custom_500(self):
        crash = Client(raise_request_exception=False)
        crash.login(username="nina", password=PW)
        with mock.patch("clinic.health_views.MedicationLogListView.get_queryset", side_effect=RuntimeError("boom")):
            r = crash.get(reverse("medication_list"))
        self.assertContains(r, "Something went wrong", status_code=500)

    def test_user_input_is_escaped(self):
        self.log(medication_name="<script>alert(1)</script>")
        self.login()
        r = self.client.get(reverse("medication_list"))
        self.assertNotContains(r, "<script>alert(1)</script>")
        self.assertContains(r, "&lt;script&gt;")

    def test_odd_query_values_do_not_crash(self):
        self.login()
        for name in ("medication_list", "immunization_list"):
            self.assertEqual(self.client.get(reverse(name), {"q": "'; DROP TABLE x;--"}).status_code, 200)
        self.assertEqual(self.client.get(reverse("medication_create"), {"student": "abc"}).status_code, 200)

    def test_navigation_and_dashboards_link_the_new_modules(self):
        self.login()
        r = self.client.get(reverse("nurse_dashboard"))
        self.assertContains(r, reverse("medication_create"))
        self.assertContains(r, reverse("immunization_list"))
        self.assertEqual(r.context["doses_today"], 0)
        self.client.logout()
        self.login("adam")
        r = self.client.get(reverse("admin_dashboard"))
        self.assertContains(r, reverse("medication_list"))
        self.assertNotContains(r, reverse("medication_create"))
        self.assertEqual(r.context["immunization_total"], 0)

    def test_default_required_vaccines_exist_after_migrations(self):
        from importlib import import_module
        migration = import_module("clinic.migrations.0005_default_required_vaccines")
        self.assertIn("MMR", migration.PRIMARY)