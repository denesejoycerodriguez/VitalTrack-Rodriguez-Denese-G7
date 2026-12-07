"""Administrator reports (BR-08): access, calculations, date-range validation, hardening."""
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from accounts.models import CustomUser

from .models import (
    ClinicVisit, HealthProfile, Immunization, MedicationLog, MedicationSchedule, RequiredVaccine, Student,
)

PW = "Str0ng-Pass-9271"
REPORT_URLS = ("report_index", "report_medication", "report_immunization", "report_visits")


def make_user(username, role=CustomUser.Role.NURSE):
    return CustomUser.objects.create_user(username=username, email=f"{username}@school.test", password=PW, role=role)


def noon(days_ago):
    return timezone.make_aware(datetime.combine(timezone.localdate() - timedelta(days=days_ago), time(12, 0)))


class Base(TestCase):
    def setUp(self):
        self.nurse = make_user("nina")
        self.admin = make_user("adam", CustomUser.Role.ADMIN)
        self.today = timezone.localdate()
        RequiredVaccine.objects.all().delete()

    def student(self, first="Ben", last="Reyes", grade="Grade 5", dob="2015-04-01", **kw):
        s = Student.objects.create(first_name=first, last_name=last, grade_level=grade, date_of_birth=dob,
                                   created_by=self.nurse, **kw)
        HealthProfile.objects.create(student=s, updated_by=self.nurse)
        return s

    def schedule(self, student, frequency="Twice daily", start_days_ago=10, end_days_ago=None, name="Salbutamol"):
        return MedicationSchedule.objects.create(
            student=student, medication_name=name, dosage=Decimal("2"), unit="puff", frequency=frequency,
            start_date=self.today - timedelta(days=start_days_ago),
            end_date=None if end_days_ago is None else self.today - timedelta(days=end_days_ago),
            created_by=self.nurse)

    def dose(self, student, days_ago=0, schedule=None, name="Salbutamol"):
        return MedicationLog.objects.create(student=student, nurse=self.nurse, schedule=schedule, medication_name=name,
                                            dosage=Decimal("2"), unit="puff", administered_at=noon(days_ago))

    def visit(self, student, days_ago=0, symptoms="Headache"):
        return ClinicVisit.objects.create(student=student, attended_by=self.nurse, symptoms=symptoms,
                                          treatment_given="Rest", visit_date=self.today - timedelta(days=days_ago))

    def rng(self, days=5):
        return {"start": self.today - timedelta(days=days - 1), "end": self.today}

    def login(self, who="adam"):
        self.client.login(username=who, password=PW)


class AccessTests(Base):
    def test_reports_require_login(self):
        for name in REPORT_URLS:
            url = reverse(name)
            self.assertRedirects(self.client.get(url), f"{reverse('login')}?next={url}", msg_prefix=name)

    def test_nurses_are_blocked_BR08(self):
        self.login("nina")
        for name in REPORT_URLS:
            self.assertEqual(self.client.get(reverse(name)).status_code, 403, name)
            self.assertEqual(self.client.get(reverse(name), self.rng()).status_code, 403, name)

    def test_inactive_admin_is_blocked(self):
        self.login()
        self.admin.is_active = False
        self.admin.save()
        self.assertNotEqual(self.client.get(reverse("report_medication")).status_code, 200)

    def test_admin_can_open_every_report_and_sees_the_links(self):
        self.login()
        for name in REPORT_URLS:
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
        self.assertContains(self.client.get(reverse("admin_dashboard")), reverse("report_index"))
        self.assertContains(self.client.get(reverse("report_index")), reverse("report_visits"))
        self.client.logout()
        self.login("nina")
        self.assertNotContains(self.client.get(reverse("nurse_dashboard")), reverse("report_index"))

    def test_reports_are_read_only(self):
        self.login()
        for name in REPORT_URLS:
            self.assertEqual(self.client.post(reverse(name), {}).status_code, 405, name)


class MedicationReportTests(Base):
    def report(self, **params):
        r = self.client.get(reverse("report_medication"), params or self.rng())
        self.assertEqual(r.status_code, 200)
        return r.context["report"], r

    def test_expected_given_and_missed(self):
        ben = self.student()
        sc = self.schedule(ben, "Twice daily", start_days_ago=10)
        for d in (0, 0, 1, 1, 2, 3):  # 6 doses in the last 5 days
            self.dose(ben, d, sc)
        self.dose(ben, 9, sc)  # outside the range
        self.dose(ben, 0)  # one-off dose, not linked to a prescription
        self.login()
        report, r = self.report()
        row = report["rows"][0]
        self.assertEqual((row["expected"], row["counted"], row["missed"]), (10, 6, 4))  # 5 days x 2 doses
        self.assertEqual(row["compliance"], 60.0)
        self.assertEqual(row["other_doses"], 1)
        self.assertEqual(report["totals"]["compliance"], 60.0)
        self.assertContains(r, "Reyes, Ben")

    def test_prescription_that_ended_early_only_expects_doses_while_active(self):
        ben = self.student()
        self.schedule(ben, "Once daily", start_days_ago=10, end_days_ago=2)
        self.login()
        report, _ = self.report()
        self.assertEqual(report["rows"][0]["expected"], 3)  # days 4, 3 and 2 ago

    def test_extra_doses_do_not_hide_misses_or_exceed_100_percent(self):
        ben = self.student()
        sc = self.schedule(ben, "Once daily", start_days_ago=10)
        for d in (0, 0, 0, 0, 0, 0, 0):
            self.dose(ben, d, sc)
        self.login()
        report, _ = self.report()
        row = report["rows"][0]
        self.assertEqual((row["expected"], row["counted"], row["missed"], row["compliance"]), (5, 5, 0, 100.0))

    def test_as_needed_prescriptions_cannot_be_missed(self):
        ben = self.student()
        sc = self.schedule(ben, "As needed")
        self.dose(ben, 0, sc)
        self.dose(ben, 1, sc)
        self.login()
        report, _ = self.report()
        row = report["rows"][0]
        self.assertEqual((row["expected"], row["missed"], row["other_doses"]), (0, 0, 2))
        self.assertIsNone(row["compliance"])

    def test_archived_students_and_future_prescriptions_are_excluded(self):
        old = self.student("Old", "Archived", is_archived=True)
        self.schedule(old)
        later = self.student("Later", "Starter")
        MedicationSchedule.objects.create(student=later, medication_name="X", dosage=1, unit="mg", frequency="Once daily",
                                          start_date=self.today + timedelta(days=3), created_by=self.nurse)
        self.login()
        report, r = self.report()
        self.assertEqual(report["rows"], [])
        self.assertContains(r, "No prescriptions were active")

    def test_defaults_to_the_last_30_days_without_parameters(self):
        self.login()
        r = self.client.get(reverse("report_medication"))
        self.assertEqual(r.context["start"], self.today - timedelta(days=29))
        self.assertEqual(r.context["end"], self.today)

    def test_date_range_validation(self):
        self.login()
        yesterday = self.today - timedelta(days=1)
        cases = (
            ({"start": self.today, "end": yesterday}, "on or after the start"),
            ({"start": self.today, "end": self.today + timedelta(days=2)}, "cannot be in the future"),
            ({"start": self.today - timedelta(days=500), "end": self.today}, "at most 366 days"),
            ({"start": "not-a-date", "end": self.today}, "Enter a valid date"),
            ({"start": self.today}, "This field is required"),
        )
        for params, text in cases:
            r = self.client.get(reverse("report_medication"), params)
            self.assertContains(r, text, msg_prefix=str(params))
            self.assertNotIn("report", r.context, params)

    def test_no_query_per_row(self):
        for i in range(8):
            s = self.student(f"Kid{i}", "Test", dob=f"2015-04-{i + 1:02d}")
            self.dose(s, 0, self.schedule(s))
        self.login()
        self.client.get(reverse("report_medication"), self.rng())  # warm up (sessions, content types)
        with CaptureQueriesContext(connection) as ctx:
            self.client.get(reverse("report_medication"), self.rng())
        self.assertLessEqual(len(ctx), 8)

    def test_names_are_escaped(self):
        s = self.student("<script>alert(1)</script>", "X")
        self.schedule(s)
        self.login()
        r = self.client.get(reverse("report_medication"), self.rng())
        self.assertNotContains(r, "<script>alert(1)</script>")
        self.assertContains(r, "&lt;script&gt;")


class ImmunizationReportTests(Base):
    def setUp(self):
        super().setUp()
        for v in ("MMR", "BCG"):
            RequiredVaccine.objects.create(grade_level="Grade 5", vaccine_type=v)

    def give(self, student, *vaccines):
        for v in vaccines:
            Immunization.objects.create(student=student, vaccine_type=v, admin_date="2024-01-01", recorded_by=self.nurse)

    def report(self, **params):
        r = self.client.get(reverse("report_immunization"), params)
        self.assertEqual(r.status_code, 200)
        return r.context["report"], r

    def test_percentage_and_missing_vaccines_BR13(self):
        ok, partial, none_ = self.student("Ok", "A"), self.student("Part", "B"), self.student("None", "C")
        self.give(ok, "MMR", "BCG")
        self.give(partial, "MMR")
        self.login()
        report, r = self.report()
        self.assertEqual((report["total"], report["compliant"], report["not_compliant_count"]), (3, 1, 2))
        self.assertEqual(report["pct"], 33.3)
        missing = {i["student"].last_name: i["missing"] for i in report["not_compliant"]}
        self.assertEqual(missing, {"B": ["BCG"], "C": ["BCG", "MMR"]})
        self.assertContains(r, "B, Part")

    def test_excluded_students_are_not_counted(self):
        self.student("Arch", "Ived", is_archived=True)
        self.student("Free", "Grade", grade="Grade 8", dob="2012-05-05")  # no requirements set for Grade 8
        self.login()
        report, _ = self.report()
        self.assertEqual((report["total"], report["no_requirements"]), (0, 1))
        self.assertIsNone(report["pct"])

    def test_extra_vaccines_do_not_make_up_for_missing_ones(self):
        s = self.student()
        self.give(s, "MMR", "HPV", "Influenza")
        self.login()
        report, _ = self.report()
        self.assertEqual(report["compliant"], 0)
        self.assertEqual(report["not_compliant"][0]["missing"], ["BCG"])

    def test_grade_filter_and_bad_grade_is_ignored(self):
        a = self.student("A", "Five")
        b = self.student("B", "Eight", grade="Grade 8", dob="2012-05-05")
        RequiredVaccine.objects.create(grade_level="Grade 8", vaccine_type="MMR")
        self.give(b, "MMR")
        self.login()
        report, _ = self.report(grade="Grade 8")
        self.assertEqual((report["total"], report["compliant"]), (1, 1))
        report, _ = self.report(grade="<script>")
        self.assertEqual(report["total"], 2)

    def test_pagination_of_the_missing_list(self):
        for i in range(12):
            self.student(f"K{i:02d}", "Late", dob=f"2015-05-{i + 1:02d}")
        self.login()
        r = self.client.get(reverse("report_immunization"))
        self.assertEqual(len(r.context["page_obj"]), 10)
        self.assertEqual(len(self.client.get(reverse("report_immunization"), {"page": 2}).context["page_obj"]), 2)
        self.assertEqual(self.client.get(reverse("report_immunization"), {"page": 9}).status_code, 404)
        self.assertEqual(self.client.get(reverse("report_immunization"), {"page": "x"}).status_code, 404)

    def test_empty_database_still_renders(self):
        self.login()
        report, r = self.report()
        self.assertEqual(report["total"], 0)
        self.assertContains(r, "Everyone is up to date")


class VisitTrendReportTests(Base):
    def test_visits_by_month_grade_and_symptom(self):
        ben = self.student()
        mia = self.student("Mia", "Cruz", grade="Grade 7", dob="2013-05-05")
        first_of_month = self.today.replace(day=1)
        self.visit(ben, 0, "Headache and dizziness")
        self.visit(ben, 1, "Headache, fever")
        self.visit(mia, 2, "student reported headache")
        last_month = (first_of_month - timedelta(days=1)).replace(day=10)
        ClinicVisit.objects.create(student=mia, attended_by=self.nurse, symptoms="Stomach ache", treatment_given="Rest",
                                   visit_date=last_month)
        self.login()
        r = self.client.get(reverse("report_visits"), {"start": last_month - timedelta(days=15), "end": self.today})
        report = r.context["report"]
        self.assertEqual(report["total"], 4)
        by_month = {m["month"]: m["total"] for m in report["months"]}
        self.assertEqual(by_month[last_month.replace(day=1)], 1)
        self.assertGreaterEqual(by_month[first_of_month], 1)
        self.assertEqual(sum(by_month.values()), 4)
        symptoms = {s["name"]: s["total"] for s in report["symptoms"]}
        self.assertEqual(symptoms["headache"], 3)
        self.assertEqual(symptoms["dizziness"], 1)
        grades = {g["student__grade_level"]: g["total"] for g in report["grades"]}
        self.assertEqual(grades, {"Grade 5": 2, "Grade 7": 2})

    def test_months_without_visits_show_zero(self):
        ben = self.student()
        self.visit(ben, 0)
        self.login()
        start = self.today - timedelta(days=100)
        r = self.client.get(reverse("report_visits"), {"start": start, "end": self.today})
        months = r.context["report"]["months"]
        self.assertGreaterEqual(len(months), 3)
        self.assertEqual(months[0]["total"], 0)
        self.assertEqual(months[-1]["total"], 1)
        self.assertEqual(months[-1]["pct"], 100)

    def test_empty_range_and_validation(self):
        self.login()
        r = self.client.get(reverse("report_visits"))
        self.assertEqual(r.context["report"]["total"], 0)
        self.assertContains(r, "No visits in this date range")
        bad = self.client.get(reverse("report_visits"), {"start": self.today, "end": self.today - timedelta(days=1)})
        self.assertContains(bad, "on or after the start")

    def test_symptom_text_is_escaped(self):
        ben = self.student()
        self.visit(ben, 0, "<b>bold</b> pain")
        self.login()
        r = self.client.get(reverse("report_visits"))
        self.assertNotContains(r, "<b>bold</b>")