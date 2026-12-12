"""Deterministic, fictional sample data in an isolated SQLite database only."""

from datetime import date, time, timedelta
from random import Random

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from academy.models import (
    AcademicYear,
    AssessmentPolicy,
    Attendance,
    Classroom,
    Course,
    Enrollment,
    Grade,
    Schedule,
    Semester,
    Student,
    Subject,
    Teacher,
    record_activity,
)
from accounts.models import User


class Command(BaseCommand):
    help = "Isi database demo kosong dengan data uji fiktif, bukan data resmi sekolah."

    @transaction.atomic
    def handle(self, *args, **options):
        if (
            not settings.DEMO
            or settings.DATABASES["default"]["ENGINE"] != "django.db.backends.sqlite3"
        ):
            raise CommandError("Hanya diizinkan jika DJANGO_ENV=demo.")
        if User.objects.filter(demo_access=True).exists():
            self.stdout.write("Data demo sudah ada. Tidak ada perubahan.")
            return
        if User.objects.exists() or AcademicYear.objects.exists():
            raise CommandError("Gunakan database demo kosong.")
        rng = Random(73)
        today = timezone.localdate()
        first = today.year if today.month >= 7 else today.year - 1
        year = AcademicYear.objects.create(name=f"{first}/{first + 1}")
        periods = [
            Semester.objects.create(
                year=year,
                name="Ganjil",
                start=date(first, 7, 1),
                end=date(first, 12, 31),
                active=today.month >= 7,
            ),
            Semester.objects.create(
                year=year,
                name="Genap",
                start=date(first + 1, 1, 1),
                end=date(first + 1, 6, 30),
                active=today.month < 7,
            ),
        ]
        period = next(term for term in periods if term.active)
        policy = AssessmentPolicy.objects.create(
            semester=period, task=30, midterm=30, exam=40, a=90, b=80, c=70
        )
        teachers = [
            Teacher.objects.create(name=name, gender=gender, code=f"DEMO-G{i + 1:02d}")
            for i, (name, gender) in enumerate(
                [
                    ("Dewi Lestari", "P"),
                    ("Arif Wibowo", "L"),
                    ("Maya Safitri", "P"),
                    ("Agus Setiawan", "L"),
                    ("Fitri Handayani", "P"),
                    ("Hendra Putra", "L"),
                    ("Rina Puspita", "P"),
                    ("Rizal Akbar", "L"),
                    ("Putri Maharani", "P"),
                    ("Fajar Saputra", "L"),
                    ("Anita Sari", "P"),
                    ("Surya Wijaya", "L"),
                    ("Rahmi Utami", "P"),
                    ("Wahyu Pratama", "L"),
                ]
            )
        ]
        subjects = [
            Subject.objects.create(code=code, name=name)
            for code, name in [
                ("MTK", "Matematika"),
                ("BIN", "Bahasa Indonesia"),
                ("IPA", "Ilmu Pengetahuan Alam"),
                ("BIG", "Bahasa Inggris"),
                ("IPS", "Ilmu Pengetahuan Sosial"),
                ("PPKN", "Pendidikan Pancasila"),
                ("SBK", "Seni Budaya"),
                ("PJOK", "Pendidikan Jasmani"),
                ("INF", "Informatika"),
                ("PA", "Pendidikan Agama"),
                ("PRK", "Prakarya"),
                ("ML", "Muatan Lokal"),
            ]
        ]
        first_names = [
            "Alya",
            "Bima",
            "Citra",
            "Dimas",
            "Elisa",
            "Farhan",
            "Gita",
            "Hanif",
            "Intan",
            "Joko",
            "Karina",
            "Luthfi",
            "Mila",
            "Naufal",
            "Oktavia",
            "Pandu",
            "Qori",
            "Rafi",
            "Siti",
            "Tegar",
            "Ulfa",
            "Vino",
            "Wulan",
            "Yusuf",
            "Zahra",
            "Bagas",
            "Nadia",
            "Gilang",
            "Reva",
            "Aziz",
            "Amira",
            "Satria",
        ]
        last_names = [
            "Pratama",
            "Wijaya",
            "Anggraini",
            "Saputra",
            "Putri",
            "Santoso",
            "Hidayat",
            "Nugraha",
            "Ramadhan",
            "Permata",
            "Setiawan",
            "Kusuma",
        ]
        attendance, grades, members = [], [], []
        for i, name in enumerate(["VII A", "VII B", "VIII A", "VIII B", "IX A", "IX B"]):
            classroom = Classroom.objects.create(
                year=year, name=name, level=name.split()[0], homeroom=teachers[i]
            )
            group = []
            for j in range(31):
                number = i * 31 + j
                student = Student.objects.create(
                    nis=f"D{number + 1:04d}",
                    name=f"{first_names[j]} {last_names[(i + j * 2) % len(last_names)]}",
                    gender="P" if j % 2 == 0 else "L",
                    birth_date=date(first - 13 - i // 2, j % 12 + 1, (number % 26) + 1),
                )
                group.append(
                    Enrollment.objects.create(year=year, classroom=classroom, student=student)
                )
            members.extend(group)
            courses = []
            for k, subject in enumerate(subjects):
                course = Course.objects.create(
                    classroom=classroom, semester=period, teacher=teachers[k], subject=subject
                )
                courses.append(course)
                for member in group:
                    grades.append(
                        Grade(
                            enrollment=member,
                            course=course,
                            task=rng.randint(70, 100),
                            midterm=rng.randint(65, 98),
                            exam=rng.randint(70, 98),
                        )
                    )
            for slot in range(20):
                day = 1 + slot // 4
                start = [time(7, 30), time(8, 30), time(10), time(11)][slot % 4]
                schedule = Schedule.objects.create(
                    course=courses[(slot + i) % 12],
                    day=day,
                    start=start,
                    end=time(start.hour + 1, start.minute),
                )
                for back in range(1, 32):
                    when = today - timedelta(days=back)
                    if when < period.start or when.isoweekday() != day:
                        continue
                    for member in group:
                        present = [91, 95, 90, 93, 96, 89, 94][when.toordinal() % 7]
                        status = rng.choices(
                            ["H", "S", "I", "A"],
                            [
                                present,
                                (100 - present) * 0.45,
                                (100 - present) * 0.35,
                                (100 - present) * 0.2,
                            ],
                        )[0]
                        attendance.append(
                            Attendance(
                                schedule=schedule, enrollment=member, date=when, status=status
                            )
                        )
        Grade.objects.bulk_create(grades, batch_size=500)
        Attendance.objects.bulk_create(attendance, batch_size=500)
        # No published passwords: demo buttons can only select these marked demo users.
        admin = User.objects.create_user(
            "admin.demo",
            role=User.Role.ADMIN,
            first_name="Admin",
            last_name="Sekolah",
            demo_access=True,
        )
        guru = User.objects.create_user(
            "guru.demo", role=User.Role.TEACHER, teacher=teachers[0], demo_access=True
        )
        User.objects.create_user(
            "siswa.demo", role=User.Role.STUDENT, student=members[0].student, demo_access=True
        )
        record_activity(admin, "Semester diaktifkan", period)
        record_activity(admin, "Bobot nilai ditetapkan", policy)
        record_activity(admin, "Jadwal ditambahkan", schedule)
        record_activity(
            guru,
            "Nilai diperbarui",
            members[0].grades.filter(course__teacher=teachers[0]).first().course,
        )
        if attendance:
            record_activity(guru, "Presensi disimpan", attendance[0].schedule)
        self.stdout.write(
            self.style.SUCCESS(
                f"Demo siap: {len(members)} siswa fiktif, {len(grades)} nilai, {len(attendance)} presensi."
            )
        )
