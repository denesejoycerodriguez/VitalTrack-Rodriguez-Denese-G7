from django.db import migrations

PRIMARY = ["BCG", "Hepatitis B", "DPT / Td / Tdap", "Polio (OPV / IPV)", "MMR"]
SECONDARY = ["Hepatitis B", "DPT / Td / Tdap", "MMR"]


def add_defaults(apps, schema_editor):
    RequiredVaccine = apps.get_model("clinic", "RequiredVaccine")
    for grade in range(1, 13):
        for vaccine in PRIMARY if grade <= 6 else SECONDARY:
            RequiredVaccine.objects.get_or_create(grade_level=f"Grade {grade}", vaccine_type=vaccine)


def remove_defaults(apps, schema_editor):
    apps.get_model("clinic", "RequiredVaccine").objects.all().delete()


class Migration(migrations.Migration):

    dependencies = [
        ("clinic", "0004_medication_immunization"),
    ]

    operations = [
        migrations.RunPython(add_defaults, remove_defaults),
    ]