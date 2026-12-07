"""Report calculations for the administrator (SDD: medication, immunization and visit-trend reports)."""
import re
from collections import Counter, defaultdict
from datetime import date

from django.db.models import Count, Q
from django.db.models.functions import TruncMonth

from .models import ClinicVisit, MedicationLog, MedicationSchedule, RequiredVaccine, Student

# How many doses per day each prescription frequency expects. "As needed" has no fixed expectation.
DOSES_PER_DAY = {
    "Once daily": 1, "Twice daily": 2, "Three times daily": 3,
    "Every 4 hours": 6, "Every 6 hours": 4, "Every 8 hours": 3, "Every 12 hours": 2,
    "As needed": None,
}


def _pct(part, whole):
    return round(100 * part / whole, 1) if whole else None


def medication_compliance(start, end):
    """Administered vs missed doses per student between start and end (active students only)."""
    schedules = list(
        MedicationSchedule.objects.select_related("student")
        .filter(student__is_archived=False, start_date__lte=end)
        .filter(Q(end_date__isnull=True) | Q(end_date__gte=start))
    )
    in_range = {"administered_at__date__gte": start, "administered_at__date__lte": end}
    given_by_schedule = {
        row["schedule_id"]: row["n"]
        for row in MedicationLog.objects.filter(schedule_id__in=[s.pk for s in schedules], **in_range)
        .values("schedule_id").annotate(n=Count("id"))  # GROUP BY schedule
    }
    one_off_by_student = {
        row["student_id"]: row["n"]
        for row in MedicationLog.objects.filter(schedule__isnull=True, student__is_archived=False, **in_range)
        .values("student_id").annotate(n=Count("id"))
    }

    rows = {}
    for sc in schedules:
        row = rows.setdefault(sc.student_id, {
            "student": sc.student, "prescriptions": 0, "expected": 0, "counted": 0, "missed": 0,
            "other_doses": one_off_by_student.get(sc.student_id, 0),
        })
        row["prescriptions"] += 1
        given = given_by_schedule.get(sc.pk, 0)
        per_day = DOSES_PER_DAY.get(sc.frequency)
        if per_day is None:  # as-needed doses are not "expected", so they can't be missed
            row["other_doses"] += given
            continue
        first, last = max(start, sc.start_date), min(end, sc.end_date or end)
        expected = max((last - first).days + 1, 0) * per_day
        counted = min(given, expected)
        row["expected"] += expected
        row["counted"] += counted
        row["missed"] += expected - counted

    result = sorted(rows.values(), key=lambda r: (r["student"].last_name, r["student"].first_name))
    for r in result:
        r["compliance"] = _pct(r["counted"], r["expected"])
    totals = {k: sum(r[k] for r in result) for k in ("prescriptions", "expected", "counted", "missed", "other_doses")}
    totals["compliance"] = _pct(totals["counted"], totals["expected"])
    return {"rows": result, "totals": totals}


def immunization_compliance(grade=None):
    """BR-13: a student is compliant only if every vaccine required for their grade has a recorded date."""
    required_by_grade = defaultdict(set)
    for g, v in RequiredVaccine.objects.values_list("grade_level", "vaccine_type"):
        required_by_grade[g].add(v)

    students = Student.objects.filter(is_archived=False).prefetch_related("immunizations").order_by("last_name", "first_name")
    if grade:
        students = students.filter(grade_level=grade)

    by_grade = {g: {"grade": g, "students": 0, "compliant": 0} for g, _ in Student.GradeLevel.choices}
    not_compliant, no_requirements = [], 0
    for s in students:
        required = required_by_grade.get(s.grade_level, set())
        if not required:
            no_requirements += 1
            continue
        missing = sorted(required - {i.vaccine_type for i in s.immunizations.all()})
        stats = by_grade[s.grade_level]
        stats["students"] += 1
        if missing:
            not_compliant.append({"student": s, "missing": missing, "required": len(required)})
        else:
            stats["compliant"] += 1

    grades = [dict(g, pct=_pct(g["compliant"], g["students"])) for g in by_grade.values() if g["students"]]
    total = sum(g["students"] for g in grades)
    compliant = sum(g["compliant"] for g in grades)
    return {
        "total": total, "compliant": compliant, "not_compliant_count": total - compliant,
        "pct": _pct(compliant, total), "grades": grades, "not_compliant": not_compliant,
        "no_requirements": no_requirements,
    }


_SPLIT = re.compile(r"[,;/\n]|\band\b|\bwith\b", re.I)
_PREFIX = re.compile(r"^(the )?(student )?(reported|complained of|complains of|has|had|c/o)\s+", re.I)


def _phrases(text):
    for part in _SPLIT.split(text or ""):
        part = _PREFIX.sub("", re.sub(r"[^a-z0-9 \-]", "", part.lower()).strip()).strip()
        if 2 <= len(part) <= 40:
            yield part


def _months(start, end):
    y, m = start.year, start.month
    while (y, m) <= (end.year, end.month):
        yield date(y, m, 1)
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def visit_trends(start, end):
    """Visit frequency by month (GROUP BY month), by grade (JOIN), and the most common symptoms."""
    visits = ClinicVisit.objects.filter(visit_date__gte=start, visit_date__lte=end)
    per_month = {
        row["month"]: row["total"]
        for row in visits.annotate(month=TruncMonth("visit_date")).values("month").annotate(total=Count("id"))
    }
    months = [{"month": m, "total": per_month.get(m, 0)} for m in _months(start, end)]
    peak = max((m["total"] for m in months), default=0)
    for m in months:
        m["pct"] = round(100 * m["total"] / peak) if peak else 0

    grades = list(
        visits.values("student__grade_level").annotate(total=Count("id")).order_by("-total", "student__grade_level")
    )
    counter = Counter(p for text in visits.values_list("symptoms", flat=True) for p in _phrases(text))
    top = counter.most_common(10)
    top_peak = top[0][1] if top else 0
    symptoms = [{"name": n, "total": c, "pct": round(100 * c / top_peak)} for n, c in top]
    return {"total": visits.count(), "months": months, "grades": grades, "symptoms": symptoms}