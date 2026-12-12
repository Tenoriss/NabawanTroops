from datetime import date, timedelta

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods

from accounts.auth import teaching_required

from . import access, records
from .lists import Listing
from .models import Attendance, Schedule, validate_session


def counts_for(records):
    counts = dict(records.order_by().values_list("status").annotate(total=Count("pk")))
    return [(code, label, counts.get(code, 0)) for code, label in Attendance.Status.choices]


def selected_date(request):
    try:
        return date.fromisoformat(request.GET.get("tanggal", ""))
    except ValueError:
        return None


@require_GET
def history(request):
    user, period = request.user, access.current_period(request)
    search = ("schedule__course__subject__name", "schedule__course__teacher__name")
    if not user.is_student:
        search += ("enrollment__student__name", "enrollment__student__nis")
    table = Listing(
        request,
        access.attendances(user, period),
        search,
        "Cari mata pelajaran atau guru…"
        if user.is_student
        else "Cari siswa, mata pelajaran, guru…",
    )
    if not user.is_student:
        table.select(
            "kelas",
            "Semua kelas",
            access.classrooms(user, period).values_list("pk", "name"),
            "enrollment__classroom_id",
        )
    table.select("status", "Semua status", Attendance.Status.choices, "status")
    when = selected_date(request)
    if when:
        table.items = table.items.filter(date=when)
    return render(
        request,
        "academy/attendance.html",
        {
            "title": "Presensi",
            "section": "presensi",
            "table": table,
            "page": table.page(12),
            "show_date": True,
            "date_filter": when,
            "totals": counts_for(table.items),
        },
    )


@teaching_required
@require_GET
def choose(request):
    user, period = request.user, access.current_period(request)
    items = access.schedules(user, period)
    table = Listing(
        request,
        items,
        ("course__subject__name", "course__teacher__name", "course__classroom__name"),
        "Cari mata pelajaran, guru, kelas…",
    )
    table.select(
        "kelas",
        "Semua kelas",
        access.classrooms(user, period).values_list("pk", "name"),
        "course__classroom_id",
    )
    table.select("hari", "Semua hari", Schedule.Day.choices, "day")
    return render(
        request,
        "academy/choose_session.html",
        {"title": "Presensi", "section": "presensi", "table": table, "page": table.page(12)},
    )


def read_statuses(data):
    result = {}
    for key in data:
        if not key.startswith("s_"):
            continue
        raw = key.removeprefix("s_")
        if (
            not raw.isdecimal()
            or len(raw) > 19
            or len(data.getlist(key)) != 1
            or int(raw) in result
        ):
            raise ValidationError("Periksa kembali daftar siswa.")
        result[int(raw)] = data[key]
    return result


@teaching_required
@require_http_methods(["GET", "POST"])
def take(request, pk):
    period = access.current_period(request)
    schedule = get_object_or_404(access.schedules(request.user, period), pk=pk)
    last = min(period.end, timezone.localdate())
    when = selected_date(request)
    if not when and "tanggal" not in request.GET:
        when = last - timedelta(days=(last.isoweekday() - schedule.day) % 7)
    context = {
        "title": "Presensi",
        "section": "presensi",
        "schedule": schedule,
        "when": when,
        "limit": last,
        "period_return": reverse("attendance"),
        "states": Attendance.Status.choices,
    }
    try:
        if not when:
            raise ValidationError("Pilih tanggal pertemuan yang benar.")
        validate_session(schedule, when)
    except ValidationError as exc:
        context["date_error"] = exc.messages[0]
        return render(
            request,
            "academy/attendance_entry.html",
            context,
            status=400 if request.method == "POST" else 200,
        )
    existing = list(schedule.attendances.filter(date=when))
    statuses = {row.enrollment_id: row.status for row in existing}
    members = list(records.roster(schedule.course, statuses))
    context["version"] = records.version(existing)
    if request.method == "POST":
        try:
            statuses = read_statuses(request.POST)
            total = records.record_attendance(
                request.user,
                period.pk,
                pk,
                when,
                statuses,
                previous=request.POST.get("version", ""),
            )
        except ValidationError as exc:
            context["entry_error"] = exc.messages[0]
            context["version"] = request.POST.get("version", "")
        else:
            messages.success(request, f"Presensi {total} siswa disimpan.")
            return redirect(
                f"{reverse('attendance')}?tanggal={when.isoformat()}&kelas={schedule.course.classroom_id}"
            )
    context["rows"] = [(member, statuses.get(member.pk)) for member in members]
    return render(request, "academy/attendance_entry.html", context)
