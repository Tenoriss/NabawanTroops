"""Serialized schedule changes preserve the link between a lesson and its history."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404

from .access import require_admin
from .models import Classroom, Course, Schedule, Semester, Teacher, record_activity


def discard_unused(course):
    if not course.schedules.exists():
        if course.grades.exists():
            raise ValidationError(
                "Jadwal terakhir mata pelajaran ini tidak bisa dihapus karena sudah memiliki nilai."
            )
        course.delete()


@transaction.atomic
def save_schedule(user, semester_id, values, pk=None):
    require_admin(user)
    semester = get_object_or_404(Semester.objects.select_for_update(), pk=semester_id)
    classroom = get_object_or_404(
        Classroom.objects.select_for_update(), pk=values["classroom"].pk, year=semester.year
    )
    teacher = get_object_or_404(
        Teacher.objects.select_for_update(), pk=values["teacher"].pk, active=True
    )
    previous = None
    item = Schedule()
    if pk:
        item = get_object_or_404(Schedule, pk=pk, course__semester=semester)
        previous = item.course
        if item.attendances.exists():
            raise ValidationError(
                "Jadwal ini sudah memiliki presensi. Buat slot baru untuk perubahan jadwal."
            )
    course, created = Course.objects.get_or_create(
        semester=semester,
        classroom=classroom,
        subject=values["subject"],
        defaults={"teacher": teacher},
    )
    if not created and course.teacher_id != teacher.pk:
        if course != previous or course.schedules.exclude(pk=pk).exists() or course.grades.exists():
            raise ValidationError(
                "Mata pelajaran di kelas ini telah memiliki guru pengampu pada semester yang sama."
            )
        course.teacher = teacher
        course.save(update_fields=["teacher"])
    item.course = course
    item.day, item.start, item.end = values["day"], values["start"], values["end"]
    item.full_clean()
    item.save()
    if previous and course != previous:
        discard_unused(previous)
    record_activity(user, "Jadwal diperbarui" if pk else "Jadwal ditambahkan", item)
    return item


@transaction.atomic
def delete_schedule(user, semester_id, pk):
    require_admin(user)
    semester = get_object_or_404(Semester.objects.select_for_update(), pk=semester_id)
    item = get_object_or_404(Schedule, pk=pk, course__semester=semester)
    course = item.course
    if item.attendances.exists():
        raise ValidationError("Jadwal ini tidak bisa dihapus karena sudah memiliki presensi.")
    record_activity(user, "Jadwal dihapus", item)
    item.delete()
    discard_unused(course)
