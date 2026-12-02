from datetime import timedelta
from unittest import mock

from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import CustomUser

from .models import ClinicVisit, HealthProfile, Student

PW = "Str0ng-Pass-9271"
AJAX = {"HTTP_X_REQUESTED_WITH": "XMLHttpRequest"}


def make_user(username, role=CustomUser.Role.NURSE):
    return CustomUser.objects.create_user(username=username, email=f"{username}@school.test", password=PW, role=role)


class ClinicBase(TestCase):
    def setUp(self):
        self.nurse = make_user("nina")
        self.nurse2 = make_user("nora")
        self.admin = make_user("adam", CustomUser.Role.ADMIN)
        self.student = Student.objects.create(
            first_name="Ben", last_name="Reyes", grade_level="Grade 5", date_of_birth="2015-04-01", created_by=self.nurse
        )
        HealthProfile.objects.create(student=self.student, allergies="Peanuts", updated_by=self.nurse)

    def login(self, username):
        self.client.login(username=username, password=PW)

    def visit(self, by=None, **kw):
        return ClinicVisit.objects.create(
            student=self.student, attended_by=by or self.nurse, symptoms="Headache", treatment_given="Rest",
            visit_date=timezone.localdate(), **kw)

    def visit_data(self, **kw):
        return {"student": self.student.pk, "visit_date": timezone.localdate(), "symptoms": "Fever",
                "treatment_given": "Rest", **kw}


# ----------------------------- Student profiles -----------------------------

class StudentTests(ClinicBase):
    data = {"first_name": "Mia", "last_name": "Santos", "grade_level": "Grade 3", "date_of_birth": "2017-02-02",
            "medical_conditions": "Asthma", "allergies": "Dust"}

    def test_login_required(self):
        for name in ("student_list", "student_create", "visit_list", "visit_create"):
            url = reverse(name)
            self.assertRedirects(self.client.get(url), f"{reverse('login')}?next={url}", msg_prefix=name)

    def test_create_valid_links_user_and_profile(self):
        self.login("nina")
        r = self.client.post(reverse("student_create"), self.data, follow=True)
        s = Student.objects.get(last_name="Santos")
        self.assertRedirects(r, reverse("student_detail", args=[s.pk]))
        self.assertContains(r, "created")
        self.assertEqual(s.created_by, self.nurse)
        self.assertEqual(s.health_profile.allergies, "Dust")  # BR-02

    def test_invalid_input_rejected(self):
        self.login("nina")
        r = self.client.post(reverse("student_create"), {**self.data, "grade_level": "Grade 99", "date_of_birth": "2999-01-01"})
        self.assertContains(r, "Select a valid choice")  # BR-12
        self.assertContains(r, "cannot be in the future")
        self.assertContains(self.client.post(reverse("student_create"), {}), "This field is required")
        self.assertEqual(Student.objects.count(), 1)

    def test_iss07_birth_date_must_fit_grade(self):
        self.login("nina")
        r = self.client.post(reverse("student_create"), {**self.data, "grade_level": "Grade 12", "date_of_birth": "2018-01-01"})
        self.assertContains(r, "Check the birth date or grade")
        self.assertEqual(Student.objects.count(), 1)

    def test_iss03_duplicate_student_rejected(self):
        self.login("nina")
        dup = {**self.data, "first_name": "ben", "last_name": "REYES", "grade_level": "Grade 5", "date_of_birth": "2015-04-01"}
        r = self.client.post(reverse("student_create"), dup)
        self.assertContains(r, "already registered")
        self.assertEqual(Student.objects.count(), 1)
        # same name but a different birth date is a different child
        r = self.client.post(reverse("student_create"), {**dup, "date_of_birth": "2015-06-01"})
        self.assertEqual(Student.objects.count(), 2)

    def test_admin_is_read_only(self):  # BR-07
        self.login("adam")
        self.assertEqual(self.client.get(reverse("student_list")).status_code, 200)
        self.assertEqual(self.client.get(reverse("student_detail", args=[self.student.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("student_create")).status_code, 403)
        self.assertEqual(self.client.post(reverse("student_create"), self.data).status_code, 403)
        self.assertEqual(self.client.get(reverse("student_edit", args=[self.student.pk])).status_code, 403)
        self.assertEqual(self.client.post(reverse("student_archive", args=[self.student.pk])).status_code, 403)
        self.assertEqual(Student.objects.count(), 1)

    def test_update_records_who_changed_it(self):
        self.login("nora")
        r = self.client.post(reverse("student_edit", args=[self.student.pk]), {**self.data, "first_name": "Benny",
                             "grade_level": "Grade 5", "date_of_birth": "2015-04-01", "last_name": "Reyes"})
        self.assertRedirects(r, reverse("student_detail", args=[self.student.pk]))
        self.student.refresh_from_db()
        self.assertEqual(self.student.first_name, "Benny")
        self.assertEqual(self.student.health_profile.updated_by, self.nurse2)

    def test_archive_hides_from_default_list_and_restore(self):  # BR-09
        self.login("nina")
        self.client.post(reverse("student_archive", args=[self.student.pk]))
        self.assertNotIn(self.student, self.client.get(reverse("student_list")).context["students"])
        self.assertIn(self.student, self.client.get(reverse("student_list") + "?archived=1").context["students"])
        self.client.post(reverse("student_archive", args=[self.student.pk]))
        self.assertIn(self.student, self.client.get(reverse("student_list")).context["students"])

    def test_search_and_grade_filter(self):
        self.login("adam")
        url = reverse("student_list")
        self.assertContains(self.client.get(url, {"q": "peanut"}), "Reyes")
        self.assertNotContains(self.client.get(url, {"q": "zzz"}), "Reyes")
        self.assertNotContains(self.client.get(url, {"grade": "Grade 1"}), "Reyes")
        self.assertContains(self.client.get(url, {"grade": "Grade 5", "q": "ben"}), "Reyes")

    def test_delete_only_after_archive(self):
        self.login("nina")
        url = reverse("student_delete", args=[self.student.pk])
        self.assertEqual(self.client.post(url).status_code, 404)
        self.client.post(reverse("student_archive", args=[self.student.pk]))
        self.client.post(url)
        self.assertFalse(Student.objects.filter(pk=self.student.pk).exists())


# ------------------------------- Clinic visits -------------------------------

class VisitTests(ClinicBase):
    def test_create_links_nurse(self):
        self.login("nina")
        r = self.client.post(reverse("visit_create"), self.visit_data(), follow=True)
        self.assertContains(r, "Clinic visit logged")
        self.assertEqual(ClinicVisit.objects.get().attended_by, self.nurse)

    def test_future_date_rejected(self):  # BR-05
        self.login("nina")
        r = self.client.post(reverse("visit_create"), self.visit_data(visit_date=timezone.localdate() + timedelta(days=2)))
        self.assertContains(r, "cannot be in the future")
        self.assertEqual(ClinicVisit.objects.count(), 0)

    def test_required_fields(self):
        self.login("nina")
        r = self.client.post(reverse("visit_create"), self.visit_data(symptoms="", treatment_given=""))
        self.assertContains(r, "This field is required")

    def test_archived_student_not_selectable(self):  # BR-09
        self.student.is_archived = True
        self.student.save()
        self.login("nina")
        self.assertContains(self.client.post(reverse("visit_create"), self.visit_data()), "Select a valid choice")

    def test_only_owner_can_edit_or_delete(self):
        v = self.visit()
        self.login("nora")
        self.assertEqual(self.client.get(reverse("visit_edit", args=[v.pk])).status_code, 403)
        self.assertEqual(self.client.post(reverse("visit_delete", args=[v.pk])).status_code, 403)
        self.assertEqual(ClinicVisit.objects.count(), 1)
        self.client.logout()
        self.login("nina")
        r = self.client.post(reverse("visit_edit", args=[v.pk]), self.visit_data(symptoms="Updated"))
        self.assertRedirects(r, reverse("visit_list"))
        v.refresh_from_db()
        self.assertEqual(v.symptoms, "Updated")
        self.client.post(reverse("visit_delete", args=[v.pk]))
        self.assertEqual(ClinicVisit.objects.count(), 0)

    def test_edit_visit_of_archived_student_still_works(self):
        v = self.visit()
        self.student.is_archived = True
        self.student.save()
        self.login("nina")
        r = self.client.post(reverse("visit_edit", args=[v.pk]), self.visit_data(symptoms="Edited"))
        self.assertRedirects(r, reverse("visit_list"))

    def test_admin_can_read_but_not_write(self):
        v = self.visit()
        self.login("adam")
        self.assertContains(self.client.get(reverse("visit_list")), "Reyes")
        self.assertEqual(self.client.get(reverse("visit_create")).status_code, 403)
        self.assertEqual(self.client.get(reverse("visit_edit", args=[v.pk])).status_code, 403)

    def test_iss08_dropdown_tells_same_name_students_apart(self):
        Student.objects.create(first_name="Ben", last_name="Reyes", grade_level="Grade 5",
                               date_of_birth="2015-09-09", created_by=self.nurse)
        self.login("nina")
        r = self.client.get(reverse("visit_create"))
        self.assertContains(r, "born 2015-04-01")
        self.assertContains(r, "born 2015-09-09")


# ------------------------------- Pop-up forms --------------------------------

class ModalTests(ClinicBase):
    def setUp(self):
        super().setUp()
        self.login("nina")

    def test_forms_are_fragments_and_prefilled(self):
        r = self.client.get(reverse("student_edit", args=[self.student.pk]), **AJAX)
        self.assertContains(r, "modal-header")
        self.assertNotContains(r, "<html")
        self.assertContains(r, 'value="2015-04-01"')

    def test_valid_save_returns_json_redirect(self):
        r = self.client.post(reverse("student_create"), {
            "first_name": "Mia", "last_name": "Santos", "grade_level": "Grade 3", "date_of_birth": "2017-02-02",
            "medical_conditions": "", "allergies": ""}, **AJAX)
        s = Student.objects.get(last_name="Santos")
        self.assertEqual(r.json(), {"ok": True, "redirect": reverse("student_detail", args=[s.pk])})

    def test_invalid_save_stays_in_popup(self):
        r = self.client.post(reverse("student_create"), {"first_name": ""}, **AJAX)
        self.assertEqual(r["Content-Type"].split(";")[0], "text/html")
        self.assertContains(r, "This field is required")
        self.assertEqual(Student.objects.count(), 1)

    def test_confirm_popups_then_post(self):
        url = reverse("student_archive", args=[self.student.pk])
        self.assertContains(self.client.get(url, **AJAX), "Archive student?")
        self.assertEqual(self.client.post(url, **AJAX).json()["redirect"], reverse("student_list"))
        self.assertContains(self.client.get(url, **AJAX), "Restore student?")
        v = self.visit()
        self.assertContains(self.client.get(reverse("visit_delete", args=[v.pk]), **AJAX), "Delete visit")
        self.assertTrue(self.client.post(reverse("visit_delete", args=[v.pk]), **AJAX).json()["ok"])

    def test_other_nurse_gets_403_in_popup(self):
        v = self.visit(by=self.nurse2)
        self.assertEqual(self.client.get(reverse("visit_edit", args=[v.pk]), **AJAX).status_code, 403)


# ------------------------------- Hardening -----------------------------------

class HardeningTests(ClinicBase):
    def test_csrf_token_required_on_post(self):
        strict = Client(enforce_csrf_checks=True)
        strict.login(username="nina", password=PW)
        r = strict.post(reverse("student_archive", args=[self.student.pk]))
        self.assertEqual(r.status_code, 403)
        self.assertContains(r, "session expired", status_code=403)
        self.student.refresh_from_db()
        self.assertFalse(self.student.is_archived)

    def test_get_requests_never_change_data(self):
        self.login("nina")
        v = self.visit()
        self.client.get(reverse("student_archive", args=[self.student.pk]))
        self.client.get(reverse("visit_delete", args=[v.pk]))
        self.student.refresh_from_db()
        self.assertFalse(self.student.is_archived)
        self.assertTrue(ClinicVisit.objects.filter(pk=v.pk).exists())

    def test_missing_records_show_custom_404(self):
        self.login("nina")
        for name in ("student_detail", "student_edit", "student_archive", "student_delete", "visit_edit", "visit_delete"):
            r = self.client.get(reverse(name, args=[9999]))
            self.assertEqual(r.status_code, 404, name)
        r = self.client.get("/no/such/page/")
        self.assertContains(r, "Page not found", status_code=404)
        self.assertNotContains(r, "Traceback", status_code=404)

    def test_unexpected_error_shows_custom_500(self):
        self.login("nina")
        crash = Client(raise_request_exception=False)
        crash.login(username="nina", password=PW)
        with mock.patch("clinic.views.StudentListView.get_queryset", side_effect=RuntimeError("boom")):
            r = crash.get(reverse("student_list"))
        self.assertContains(r, "Something went wrong", status_code=500)
        self.assertNotContains(r, "boom", status_code=500)

    def test_student_and_profile_saved_together_or_not_at_all(self):
        crash = Client(raise_request_exception=False)
        crash.login(username="nina", password=PW)
        data = {"first_name": "Mia", "last_name": "Santos", "grade_level": "Grade 3", "date_of_birth": "2017-02-02",
                "medical_conditions": "", "allergies": ""}
        with mock.patch("clinic.models.HealthProfile.save", side_effect=RuntimeError("db down")):
            r = crash.post(reverse("student_create"), data)
        self.assertEqual(r.status_code, 500)
        self.assertFalse(Student.objects.filter(last_name="Santos").exists())  # rolled back

    def test_lists_are_paginated_and_keep_filters(self):
        for i in range(11):
            Student.objects.create(first_name=f"Kid{i:02d}", last_name="Test", grade_level="Grade 5",
                                   date_of_birth="2015-01-01", created_by=self.nurse)
        self.login("nina")
        r = self.client.get(reverse("student_list"))
        self.assertEqual(len(r.context["students"]), 10)
        r = self.client.get(reverse("student_list"), {"page": 2})
        self.assertEqual(len(r.context["students"]), 2)
        r = self.client.get(reverse("student_list"), {"q": "Test", "page": 1})
        self.assertContains(r, "q=Test&amp;page=2")
        self.assertEqual(self.client.get(reverse("student_list"), {"page": 999}).status_code, 404)
        self.assertEqual(self.client.get(reverse("visit_list"), {"page": "abc"}).status_code, 404)

    def test_full_page_forms_work_without_javascript(self):
        self.login("nina")
        v = self.visit()
        self.student.is_archived = True
        self.student.save()
        for name, args in (("student_create", []), ("student_edit", [self.student.pk]),
                           ("student_archive", [self.student.pk]), ("student_delete", [self.student.pk]),
                           ("visit_create", []), ("visit_edit", [v.pk]), ("visit_delete", [v.pk])):
            self.assertEqual(self.client.get(reverse(name, args=args)).status_code, 200, name)

    def test_odd_query_values_do_not_crash(self):
        self.login("nina")
        self.assertEqual(self.client.get(reverse("visit_create"), {"student": "abc"}).status_code, 200)
        self.assertEqual(self.client.get(reverse("student_list"), {"q": "'; DROP TABLE x;--", "grade": "<b>"}).status_code, 200)
        self.assertEqual(Student.objects.count(), 1)

    def test_user_input_is_escaped(self):
        self.login("nina")
        Student.objects.filter(pk=self.student.pk).update(first_name="<script>alert(1)</script>")
        r = self.client.get(reverse("student_list"))
        self.assertNotContains(r, "<script>alert(1)</script>")
        self.assertContains(r, "&lt;script&gt;")


class DashboardIntegrationTests(ClinicBase):
    def test_nurse_dashboard_links_and_stats(self):
        self.login("nina")
        r = self.client.get(reverse("nurse_dashboard"))
        self.assertContains(r, reverse("student_create"))
        self.assertEqual(r.context["active_students"], 1)

    def test_admin_dashboard_links_view_only(self):
        self.login("adam")
        r = self.client.get(reverse("admin_dashboard"))
        self.assertContains(r, reverse("student_list"))
        self.assertNotContains(r, reverse("student_create"))
