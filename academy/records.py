"""Atomic class registers. Input mappings are keyed by Enrollment, never a client-provided class."""

from hashlib import sha256

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404

from . import access
from .models import Attendance, Enrollment, Grade, Semester, record_activity, validate_session


def version(rows):
    """Detect stale class registers rather than overwriting a colleague's corrections."""
    stamps = sorted((obj.pk, obj.updated_at.isoformat()) for obj in rows)
    return sha256(repr(stamps).encode()).hexdigest()


def check_version(previous, current):
    if previous is not None and previous != version(current):
        raise ValidationError(
            "Data sudah berubah sejak halaman dibuka. Muat ulang sebelum melanjutkan."
        )


def roster(course, previous=()):
    # Keep records of previously active students visible for corrections.
    return (
        Enrollment.objects.filter(classroom_id=course.classroom_id)
        .filter(Q(student__active=True) | Q(pk__in=previous))
        .select_related("student")
    )


def locked_period(user, period_id):
    if not (user.is_admin or user.is_teacher):
        raise PermissionDenied
    return get_object_or_404(Semester.objects.select_for_update(), pk=period_id)


def checked_members(course, submitted, previous=()):
    members = roster(course, previous).select_for_update(of=("self",)).in_bulk()
    if not submitted or not set(submitted).issubset(members):
        raise ValidationError("Daftar siswa tidak valid atau sudah berubah. Muat ulang halaman.")
    return members


@transaction.atomic
def record_attendance(user, period_id, schedule_id, date, statuses, *, previous=None):
    period = locked_period(user, period_id)
    schedule = get_object_or_404(access.schedules(user, period), pk=schedule_id)
    validate_session(schedule, date)
    existing = Attendance.objects.filter(schedule=schedule, date=date)
    check_version(previous, existing)
    members = checked_members(schedule.course, statuses, existing.values("enrollment_id"))
    if set(members) != set(statuses):
        raise ValidationError("Lengkapi presensi untuk seluruh siswa di kelas ini.")
    if any(status not in Attendance.Status.values for status in statuses.values()):
        raise ValidationError("Status presensi tidak valid.")
    entries = [
        Attendance(schedule=schedule, enrollment=members[pk], date=date, status=value)
        for pk, value in statuses.items()
    ]
    Attendance.objects.bulk_create(
        entries,
        update_conflicts=True,
        update_fields=["status", "updated_at"],
        unique_fields=["schedule", "enrollment", "date"],
    )
    record_activity(user, f"Presensi disimpan · {date:%d/%m/%Y} · {len(entries)} siswa", schedule)
    return len(entries)


@transaction.atomic
def record_grades(user, period_id, course_id, scores, *, previous=None):
    period = locked_period(user, period_id)
    course = get_object_or_404(access.courses(user, period), pk=course_id)
    check_version(previous, course.grades.all())
    members = checked_members(course, scores, course.grades.values("enrollment_id"))
    entries = []
    for pk, (task, midterm, exam) in scores.items():
        if task is midterm is exam is None:
            raise ValidationError("Isi paling sedikit satu komponen nilai untuk siswa yang diubah.")
        entry = Grade(enrollment=members[pk], course=course, task=task, midterm=midterm, exam=exam)
        # The course/roster FKs were checked under lock and uniqueness is the upsert key.
        entry.full_clean(exclude=["enrollment", "course"], validate_constraints=False)
        entries.append(entry)
    Grade.objects.bulk_create(
        entries,
        update_conflicts=True,
        update_fields=["task", "midterm", "exam", "updated_at"],
        unique_fields=["course", "enrollment"],
    )
    record_activity(user, f"Nilai diperbarui · {len(entries)} siswa", course)
    return len(entries)
