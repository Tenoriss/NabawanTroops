"""Shared scopes for lists, dashboards, write services, reports and downloads."""

from django.core.exceptions import PermissionDenied
from django.db.models import Q

from .models import Attendance, Classroom, Course, Enrollment, Grade, Schedule, Semester


def periods(user):
    items = Semester.objects.select_related("year", "policy")
    if user.is_admin:
        return items
    if user.is_teacher:
        return items.filter(
            Q(courses__teacher_id=user.teacher_id)
            | Q(year__classrooms__homeroom_id=user.teacher_id)
        ).distinct()
    return items.filter(year__enrollments__student_id=user.student_id).distinct()


def current_period(request):
    if not hasattr(request, "academic_period"):
        available = periods(request.user)
        selected = request.session.get("period_id")
        choice = available.filter(pk=selected).first() if selected else None
        request.academic_period = choice or available.order_by("-active", "-start").first()
    return request.academic_period


def courses(user, period):
    items = Course.objects.filter(semester=period).select_related(
        "subject", "classroom__year", "teacher", "semester__policy"
    )
    if user.is_admin:
        return items
    if user.is_teacher:
        return items.filter(teacher_id=user.teacher_id)
    return items.filter(classroom__enrollments__student_id=user.student_id)


def classrooms(user, period):
    if not period:
        return Classroom.objects.none()
    items = Classroom.objects.filter(year=period.year).select_related("year", "homeroom")
    if user.is_admin:
        return items
    if user.is_teacher:
        return items.filter(
            Q(homeroom_id=user.teacher_id)
            | Q(courses__teacher_id=user.teacher_id, courses__semester=period)
        ).distinct()
    return items.filter(enrollments__student_id=user.student_id)


def enrollments(user, period):
    items = Enrollment.objects.filter(classroom__in=classrooms(user, period)).select_related(
        "student", "classroom__homeroom", "year"
    )
    if user.is_student:
        return items.filter(student_id=user.student_id)
    return items


def schedules(user, period):
    return Schedule.objects.filter(course__in=courses(user, period)).select_related(
        "course__teacher", "course__classroom", "course__subject", "course__semester"
    )


def attendances(user, period):
    records = Attendance.objects.filter(schedule__course__in=courses(user, period)).select_related(
        "schedule__course__classroom",
        "schedule__course__teacher",
        "schedule__course__subject",
        "enrollment__student",
    )
    if user.is_student:
        return records.filter(enrollment__student_id=user.student_id)
    return records


def grades(user, period):
    records = Grade.objects.filter(course__in=courses(user, period)).select_related(
        "course__subject",
        "course__teacher",
        "course__semester__policy",
        "course__classroom",
        "enrollment__student",
    )
    if user.is_student:
        return records.filter(enrollment__student_id=user.student_id)
    return records


def require_admin(user):
    if not user.is_admin:
        raise PermissionDenied
