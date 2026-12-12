from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.db.models import Count, Prefetch
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from accounts.auth import admin_required, roles_required
from accounts.models import User

from . import access, scheduling
from .forms import ScheduleForm
from .lists import Listing
from .models import Schedule, Teacher


@require_GET
def schedule_list(request):
    user, period = request.user, access.current_period(request)
    lessons = access.schedules(user, period)
    table = Listing(
        request,
        lessons,
        ("course__subject__name", "course__teacher__name", "course__classroom__name"),
        "Cari mata pelajaran, guru, kelas…",
    )
    if not user.is_student:
        table.select(
            "kelas",
            "Semua kelas",
            access.classrooms(user, period).values_list("id", "name"),
            "course__classroom_id",
        )
    if user.is_admin:
        teachers = (
            Teacher.objects.filter(courses__semester=period).distinct()
            if period
            else Teacher.objects.none()
        )
        table.select("guru", "Semua guru", teachers.values_list("id", "name"), "course__teacher_id")
    table.select("hari", "Semua hari", Schedule.Day.choices, "day")
    return render(
        request,
        "academy/schedule.html",
        {"title": "Jadwal Pelajaran", "section": "jadwal", "table": table, "page": table.page(12)},
    )


@admin_required
@require_http_methods(["GET", "POST"])
def schedule_edit(request, pk=None):
    period = access.current_period(request)
    if not period:
        messages.error(request, "Buat tahun ajaran dan semester terlebih dahulu.")
        return redirect("master", module="semester")
    item = get_object_or_404(access.schedules(request.user, period), pk=pk) if pk else None
    form = ScheduleForm(
        request.POST if request.method == "POST" else None, instance=item, period=period
    )
    if request.method == "POST" and form.is_valid():
        try:
            item = scheduling.save_schedule(request.user, period.pk, form.cleaned_data, pk)
        except ValidationError as exc:
            form.add_error(None, exc.messages)
        except IntegrityError:
            form.add_error(
                None, "Jadwal tidak dapat disimpan. Muat ulang untuk melihat data terbaru."
            )
        else:
            messages.success(request, "Jadwal pelajaran disimpan.")
            return redirect(
                f"{reverse('schedule')}?kelas={item.course.classroom_id}&hari={item.day}"
            )
    return render(
        request,
        "academy/editor.html",
        {
            "title": "Jadwal Pelajaran",
            "section": "jadwal",
            "symbol": "calendar-days",
            "form": form,
            "period_return": reverse("schedule"),
            "cancel": reverse("schedule"),
            "show_period": True,
            "heading": "Ubah Jadwal" if pk else "Tambah Jadwal",
        },
    )


@admin_required
@require_POST
def schedule_delete(request, pk):
    period = access.current_period(request)
    if period:
        try:
            scheduling.delete_schedule(request.user, period.pk, pk)
        except ValidationError as exc:
            messages.error(request, exc.messages[0])
        else:
            messages.success(request, "Jadwal dihapus.")
    return redirect("schedule")


@roles_required(User.Role.TEACHER)
@require_GET
def teacher_classes(request):
    period = access.current_period(request)
    courses = access.courses(request.user, period)
    classes = (
        access.classrooms(request.user, period)
        .annotate(student_count=Count("enrollments", distinct=True))
        .prefetch_related(Prefetch("courses", courses, to_attr="subjects_taught"))
    )
    return render(
        request,
        "academy/classes.html",
        {"title": "Kelas Saya", "section": "kelas-saya", "classes": classes},
    )
