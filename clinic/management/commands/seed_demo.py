from datetime import date, datetime, time, timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts.models import CustomUser
from clinic.models import (
    ClinicVisit, HealthProfile, Immunization, MedicationLog, MedicationSchedule, RequiredVaccine, Student,
)

# (first, last, grade, years old, conditions, allergies)
STUDENTS = [
    ("Sofia", "Garcia", "Grade 7", 12, "Asthma", "Peanuts"),
    ("Miguel", "Santos", "Grade 5", 10, "", "Shrimp"),
    ("Bianca", "Reyes", "Grade 9", 14, "Migraine", ""),
    ("Gabriel", "Mendoza", "Grade 3", 8, "", "Dust"),
    ("Hannah", "Villanueva", "Grade 11", 16, "Type 1 diabetes", ""),
    ("Lucas", "Bautista", "Grade 1", 6, "", "Eggs"),
    ("Isabelle", "Navarro", "Grade 6", 11, "Mild scoliosis", ""),
    ("Carlo", "Domingo", "Grade 10", 15, "", "Penicillin"),
]
VISITS = [
    ("Headache and dizziness", "Rested 30 minutes and drank water"),
    ("Stomach ache", "Warm water and rest; parent informed"),
    ("Minor scrape on knee", "Cleaned wound and applied bandage"),
    ("Fever 38.2 C", "Paracetamol given; sent home with guardian"),
    ("Nosebleed", "Pinched nose, cold compress, rested 15 minutes"),
    ("Sore throat and cough", "Warm water, observed; advised to see a doctor"),
]


class Command(BaseCommand):
    help = "Create sample students, health profiles and clinic visits for demonstration (safe to run twice)."

    def add_arguments(self, parser):
        parser.add_argument("--nurse", help="Username of the nurse who owns the sample records (default: first active nurse)")
        parser.add_argument(
            "--reset-medication", action="store_true",
            help="Replace the sample students' prescriptions and doses with fresh ones",
        )
        
    @transaction.atomic
    def handle(self, *args, **options):
        nurses = CustomUser.objects.filter(role=CustomUser.Role.NURSE, is_active=True)
        nurse = nurses.filter(username=options["nurse"]).first() if options["nurse"] else nurses.order_by("pk").first()
        if nurse is None:
            raise CommandError("No active nurse account found. Create and approve a nurse account first.")

        today = timezone.localdate()
        created = 0
        for i, (first, last, grade, age, conditions, allergies) in enumerate(STUDENTS):
            dob = date(today.year - age, 3, 15 + i)  # always a past date that fits the grade rule
            student, is_new = Student.objects.get_or_create(
                first_name=first, last_name=last, date_of_birth=dob,
                defaults={"grade_level": grade, "created_by": nurse},
            )
            if not is_new:
                continue
            created += 1
            HealthProfile.objects.create(
                student=student, medical_conditions=conditions, allergies=allergies, updated_by=nurse
            )
            for n in range(1 + i % 3):
                symptoms, treatment = VISITS[(i + n) % len(VISITS)]
                ClinicVisit.objects.create(
                    student=student, attended_by=nurse, symptoms=symptoms, treatment_given=treatment,
                    visit_date=today - timedelta(days=2 + i * 2 + n * 5),
                )

        # Prescriptions, doses and immunizations for the sample students (only when they have none yet)
        for i, (first, last, grade, age, *_rest) in enumerate(STUDENTS):
            student = Student.objects.filter(first_name=first, last_name=last, grade_level=grade).first()
            if student is None:
                continue
            if not student.immunizations.exists():
                required = list(RequiredVaccine.objects.filter(grade_level=grade).values_list("vaccine_type", flat=True))
                for vaccine in required[: max(1, len(required) - (i % 3))]:  # some students are missing a vaccine
                    Immunization.objects.create(
                        student=student, vaccine_type=vaccine, recorded_by=nurse,
                        admin_date=max(student.date_of_birth + timedelta(days=60), today - timedelta(days=200 + i * 30)),
                    )
            if options["reset_medication"]:
                MedicationLog.objects.filter(student=student).delete()
                MedicationSchedule.objects.filter(student=student).delete()
            if i % 2 == 0 and not student.medication_schedules.exists():
                schedule = MedicationSchedule.objects.create(
                    student=student, medication_name=["Salbutamol", "Cetirizine", "Insulin", "Paracetamol"][i // 2 % 4],
                    dosage="2.00" if i == 0 else "5.00", unit="puff" if i == 0 else "mg", frequency="Twice daily",
                    start_date=today - timedelta(days=6), created_by=nurse,
                )
                # Twice-daily doses for the past 6 days; a few are skipped so the compliance report has something to show
                for days_ago in range(1, 7):
                    for hour in (8, 14):
                        if (days_ago + hour + i) % 7 == 0:
                            continue
                        when = timezone.make_aware(datetime.combine(today - timedelta(days=days_ago), time(hour, 0)))
                        MedicationLog.objects.create(
                            student=student, nurse=nurse, schedule=schedule, medication_name=schedule.medication_name,
                            dosage=schedule.dosage, unit=schedule.unit, administered_at=when,
                        )
        self.stdout.write(self.style.SUCCESS(f"Sample data ready ({created} new students for nurse '{nurse.username}')."))