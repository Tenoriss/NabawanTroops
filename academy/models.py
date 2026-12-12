from datetime import time
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Lower
from django.utils import timezone


class AcademicYear(models.Model):
    name = models.CharField("Tahun ajaran", max_length=32, unique=True)

    class Meta:
        ordering = ["-name"]
        constraints = [models.UniqueConstraint(Lower("name"), name="unique_year_name")]

    def __str__(self):
        return self.name


class Semester(models.Model):
    year = models.ForeignKey(
        AcademicYear, models.PROTECT, related_name="semesters", verbose_name="Tahun ajaran"
    )
    name = models.CharField("Nama semester", max_length=48)
    start = models.DateField("Tanggal mulai")
    end = models.DateField("Tanggal selesai")
    active = models.BooleanField("Semester aktif", default=False)

    class Meta:
        ordering = ["-start", "-id"]
        constraints = [
            models.UniqueConstraint("year", Lower("name"), name="unique_semester_name_in_year"),
            models.UniqueConstraint(
                fields=["active"], condition=Q(active=True), name="one_active_semester"
            ),
            models.CheckConstraint(condition=Q(start__lte=F("end")), name="semester_ordered_dates"),
        ]

    def __str__(self):
        return f"{self.year} · {self.name}"

    def clean(self):
        if self.start and self.end:
            if self.start > self.end:
                raise ValidationError({"end": "Tanggal selesai tidak boleh sebelum tanggal mulai."})
            if (
                Semester.objects.exclude(pk=self.pk)
                .filter(start__lte=self.end, end__gte=self.start)
                .exists()
            ):
                raise ValidationError("Rentang tanggal bertumpang tindih dengan semester lain.")
            if (
                self.pk
                and Attendance.objects.filter(schedule__course__semester=self)
                .exclude(date__range=(self.start, self.end))
                .exists()
            ):
                raise ValidationError(
                    "Rentang ini tidak mencakup seluruh presensi yang sudah disimpan."
                )
        if self.pk and self.courses.exclude(classroom__year_id=self.year_id).exists():
            raise ValidationError("Tahun ajaran tidak bisa diganti setelah jadwal dibuat.")


class AssessmentPolicy(models.Model):
    semester = models.OneToOneField(
        Semester, models.PROTECT, related_name="policy", verbose_name="Semester"
    )
    task = models.PositiveSmallIntegerField("Bobot tugas (%)", validators=[MaxValueValidator(100)])
    midterm = models.PositiveSmallIntegerField("Bobot UTS (%)", validators=[MaxValueValidator(100)])
    exam = models.PositiveSmallIntegerField("Bobot UAS (%)", validators=[MaxValueValidator(100)])
    a = models.PositiveSmallIntegerField("Batas bawah A", validators=[MaxValueValidator(100)])
    b = models.PositiveSmallIntegerField("Batas bawah B", validators=[MaxValueValidator(100)])
    c = models.PositiveSmallIntegerField("Batas bawah C", validators=[MaxValueValidator(100)])

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(task=100 - F("midterm") - F("exam")), name="weights_sum_100"
            ),
            models.CheckConstraint(
                condition=Q(a__lte=100, a__gt=F("b"), b__gt=F("c")), name="ordered_thresholds"
            ),
        ]

    def clean(self):
        if (
            None not in (self.task, self.midterm, self.exam)
            and self.task + self.midterm + self.exam != 100
        ):
            raise ValidationError("Jumlah ketiga bobot harus tepat 100%.")
        if None not in (self.a, self.b, self.c) and not self.a > self.b > self.c:
            raise ValidationError(
                "Batas nilai harus berurutan: A lebih tinggi dari B, dan B lebih tinggi dari C."
            )

    def calculate(self, task, midterm, exam):
        if None in (task, midterm, exam):
            return None, None
        total = (
            Decimal(task) * self.task + Decimal(midterm) * self.midterm + Decimal(exam) * self.exam
        )
        value = (total / 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        for minimum, mark in [(self.a, "A"), (self.b, "B"), (self.c, "C")]:
            if value >= minimum:
                return value, mark
        return value, "D"

    def __str__(self):
        return str(self.semester)


class Person(models.Model):
    class Gender(models.TextChoices):
        MALE = "L", "Laki-laki"
        FEMALE = "P", "Perempuan"

    name = models.CharField("Nama lengkap", max_length=150)
    gender = models.CharField("Jenis kelamin", max_length=1, choices=Gender, blank=True)
    address = models.TextField("Alamat", blank=True, max_length=500)
    active = models.BooleanField("Aktif", default=True)

    class Meta:
        abstract = True
        ordering = ["name", "id"]

    def __str__(self):
        return self.name


class Teacher(Person):
    code = models.CharField("NIP / ID guru", max_length=48, blank=True, null=True, unique=True)
    phone = models.CharField(
        "Nomor kontak",
        max_length=32,
        blank=True,
        validators=[RegexValidator(r"^[+\d\s().-]{5,32}$", "Periksa format nomor kontak.")],
    )

    class Meta(Person.Meta):
        constraints = [models.UniqueConstraint(Lower("code"), name="unique_teacher_code")]


class Student(Person):
    nis = models.CharField("NIS / ID siswa", max_length=48, unique=True)
    birth_date = models.DateField("Tanggal lahir", null=True, blank=True)

    class Meta(Person.Meta):
        constraints = [models.UniqueConstraint(Lower("nis"), name="unique_student_nis")]

    def clean(self):
        if self.birth_date and self.birth_date > timezone.localdate():
            raise ValidationError({"birth_date": "Tanggal lahir tidak boleh di masa depan."})

    def __str__(self):
        return f"{self.name} ({self.nis})"


class Classroom(models.Model):
    name = models.CharField("Nama kelas", max_length=50)
    level = models.CharField("Tingkat kelas", max_length=25, blank=True)
    homeroom = models.ForeignKey(
        Teacher,
        models.PROTECT,
        related_name="homerooms",
        null=True,
        blank=True,
        verbose_name="Wali kelas",
    )
    year = models.ForeignKey(
        AcademicYear, models.PROTECT, related_name="classrooms", verbose_name="Tahun ajaran"
    )

    class Meta:
        ordering = ["name", "id"]
        constraints = [
            models.UniqueConstraint("year", Lower("name"), name="unique_classroom_name_in_year")
        ]

    def __str__(self):
        return f"{self.name} · {self.year}"

    def clean(self):
        if self.pk and (
            self.enrollments.exclude(year_id=self.year_id).exists()
            or self.courses.exclude(semester__year_id=self.year_id).exists()
        ):
            raise ValidationError(
                {"year": "Kelas sudah memiliki siswa atau jadwal pada tahun ajaran asal."}
            )


class Enrollment(models.Model):
    student = models.ForeignKey(Student, models.PROTECT, related_name="enrollments")
    year = models.ForeignKey(AcademicYear, models.PROTECT, related_name="enrollments")
    classroom = models.ForeignKey(Classroom, models.PROTECT, related_name="enrollments")

    class Meta:
        ordering = ["student__name", "student__nis"]
        constraints = [
            models.UniqueConstraint(fields=["student", "year"], name="student_once_per_year")
        ]

    def clean(self):
        if self.classroom_id and self.classroom.year_id != self.year_id:
            raise ValidationError("Tahun ajaran harus sesuai dengan kelas.")
        if self.pk and (self.grades.exists() or self.attendances.exists()):
            if not Enrollment.objects.filter(
                pk=self.pk, classroom_id=self.classroom_id, student_id=self.student_id
            ).exists():
                raise ValidationError(
                    "Keanggotaan yang sudah memiliki presensi atau nilai tidak dapat dipindahkan."
                )

    def __str__(self):
        return str(self.student)


class Subject(models.Model):
    code = models.CharField("Kode mata pelajaran", max_length=32, unique=True)
    name = models.CharField("Nama mata pelajaran", max_length=100)
    description = models.TextField("Keterangan", max_length=500, blank=True)

    class Meta:
        ordering = ["name", "id"]
        constraints = [models.UniqueConstraint(Lower("code"), name="unique_subject_code")]

    def __str__(self):
        return self.name


class Course(models.Model):
    classroom = models.ForeignKey(Classroom, models.PROTECT, related_name="courses")
    subject = models.ForeignKey(Subject, models.PROTECT, related_name="courses")
    teacher = models.ForeignKey(Teacher, models.PROTECT, related_name="courses")
    semester = models.ForeignKey(Semester, models.PROTECT, related_name="courses")

    class Meta:
        ordering = ["classroom__name", "subject__name", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["semester", "classroom", "subject"], name="course_once_per_subject"
            )
        ]

    def clean(self):
        if (
            self.classroom_id
            and self.semester_id
            and self.classroom.year_id != self.semester.year_id
        ):
            raise ValidationError("Kelas tidak berasal dari tahun ajaran semester ini.")

    def __str__(self):
        return f"{self.classroom.name} · {self.subject.name}"


class Schedule(models.Model):
    class Day(models.IntegerChoices):
        MON = 1, "Senin"
        TUE = 2, "Selasa"
        WED = 3, "Rabu"
        THU = 4, "Kamis"
        FRI = 5, "Jumat"
        SAT = 6, "Sabtu"
        SUN = 7, "Minggu"

    course = models.ForeignKey(Course, models.PROTECT, related_name="schedules")
    day = models.PositiveSmallIntegerField("Hari", choices=Day)
    start = models.TimeField("Jam mulai")
    end = models.TimeField("Jam selesai")

    class Meta:
        ordering = ["day", "start", "course__classroom__name", "id"]
        constraints = [
            models.CheckConstraint(condition=Q(start__lt=F("end")), name="ordered_lesson_times"),
            models.CheckConstraint(condition=Q(day__range=(1, 7)), name="lesson_weekday"),
        ]
        indexes = [models.Index(fields=["day", "start", "end"])]

    def __str__(self):
        return f"{self.get_day_display()}, {self.start:%H:%M} · {self.course}"

    def clean(self):
        if not isinstance(self.start, time) or not isinstance(self.end, time):
            return
        if self.start >= self.end:
            raise ValidationError("Jam selesai harus setelah jam mulai.")
        if self.course_id:
            course = self.course
            overlaps = Schedule.objects.exclude(pk=self.pk).filter(
                course__semester=course.semester,
                day=self.day,
                start__lt=self.end,
                end__gt=self.start,
            )
            if overlaps.filter(course__classroom=course.classroom).exists():
                raise ValidationError("Kelas ini sudah memiliki jadwal pada waktu tersebut.")
            if overlaps.filter(course__teacher=course.teacher).exists():
                raise ValidationError("Guru ini sudah mengajar pada waktu tersebut.")


class Attendance(models.Model):
    class Status(models.TextChoices):
        PRESENT = "H", "Hadir"
        SICK = "S", "Sakit"
        EXCUSED = "I", "Izin"
        ABSENT = "A", "Alpa"

    schedule = models.ForeignKey(Schedule, models.PROTECT, related_name="attendances")
    enrollment = models.ForeignKey(Enrollment, models.PROTECT, related_name="attendances")
    date = models.DateField("Tanggal", db_index=True)
    status = models.CharField("Kehadiran", max_length=1, choices=Status)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date", "-schedule__start", "enrollment__student__name", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["schedule", "enrollment", "date"], name="attendance_once_per_lesson"
            ),
            models.CheckConstraint(
                condition=Q(status__in=["H", "S", "I", "A"]), name="valid_attendance_status"
            ),
        ]

    def clean(self):
        if (
            self.schedule_id
            and self.enrollment_id
            and self.schedule.course.classroom_id != self.enrollment.classroom_id
        ):
            raise ValidationError("Siswa tidak terdaftar di kelas ini.")
        if self.schedule_id and self.date:
            validate_session(self.schedule, self.date)


def validate_session(schedule, date):
    semester = schedule.course.semester
    if not semester.start <= date <= min(semester.end, timezone.localdate()):
        raise ValidationError("Tanggal harus dalam semester yang dipilih dan tidak di masa depan.")
    if schedule.day != date.isoweekday():
        raise ValidationError(f"Sesuai jadwal, pilih hari {schedule.get_day_display()}.")


def score_field(label):
    return models.DecimalField(
        label,
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )


class Grade(models.Model):
    enrollment = models.ForeignKey(Enrollment, models.PROTECT, related_name="grades")
    course = models.ForeignKey(Course, models.PROTECT, related_name="grades")
    task = score_field("Tugas")
    midterm = score_field("UTS")
    exam = score_field("UAS")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["course__subject__name", "enrollment__student__name", "id"]
        constraints = [
            models.UniqueConstraint(fields=["course", "enrollment"], name="grade_once_per_course"),
            models.CheckConstraint(
                condition=Q(task__isnull=False) | Q(midterm__isnull=False) | Q(exam__isnull=False),
                name="at_least_one_grade",
            ),
            models.CheckConstraint(condition=Q(task__range=(0, 100)), name="valid_task"),
            models.CheckConstraint(condition=Q(midterm__range=(0, 100)), name="valid_midterm"),
            models.CheckConstraint(condition=Q(exam__range=(0, 100)), name="valid_exam"),
        ]

    def clean(self):
        if (
            self.course_id
            and self.enrollment_id
            and self.course.classroom_id != self.enrollment.classroom_id
        ):
            raise ValidationError("Siswa tidak terdaftar di kelas ini.")

    @property
    def result(self):
        policy = getattr(self.course.semester, "policy", None)
        return policy.calculate(self.task, self.midterm, self.exam) if policy else (None, None)


class Activity(models.Model):
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, models.SET_NULL, null=True, related_name="activities"
    )
    summary = models.CharField(max_length=160)
    reference = models.CharField(max_length=80)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]


def record_activity(user, summary, obj):
    Activity.objects.create(
        actor=user, summary=summary, reference=f"{obj._meta.label_lower}:{obj.pk}"
    )
