from django.conf import settings
from django.http import FileResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET

from accounts.auth import roles_required
from accounts.models import User

from . import access
from .attendance import counts_for
from .lists import Listing
from .pdf import build_pdf

report_access = roles_required(User.Role.ADMIN, User.Role.STUDENT)


@report_access
@require_GET
def index(request):
    user, period = request.user, access.current_period(request)
    members = access.enrollments(user, period)
    if user.is_student and (member := members.first()):
        return redirect("report", period_id=period.pk, pk=member.pk)
    table = Listing(request, members, ("student__name", "student__nis"), "Cari nama atau NIS…")
    table.select(
        "kelas",
        "Semua kelas",
        access.classrooms(user, period).values_list("pk", "name"),
        "classroom_id",
    )
    return render(
        request,
        "academy/reports.html",
        {"title": "Rapor Akademik", "section": "rapor", "table": table, "page": table.page()},
    )


def report_context(request, period_id, pk):
    # Resolve both identifiers from the viewer's scoped querysets, also for direct download.
    user = request.user
    period = get_object_or_404(access.periods(user), pk=period_id)
    member = get_object_or_404(access.enrollments(user, period), pk=pk)
    courses = access.courses(user, period).filter(classroom_id=member.classroom_id)
    grades = {g.course_id: g for g in access.grades(user, period).filter(enrollment=member)}
    rows = []
    for course in courses:
        grade = grades.get(course.pk)
        value, predicate = grade.result if grade else (None, None)
        rows.append((course.subject, grade, value, predicate))
    policy = getattr(period, "policy", None)
    legend = (
        f"Bobot: Tugas {policy.task}%, UTS {policy.midterm}%, UAS {policy.exam}%."
        if policy
        else "Kebijakan nilai belum ditentukan."
    )
    return {
        "title": "Rapor Akademik",
        "section": "rapor",
        "demo": settings.DEMO,
        "member": member,
        "period_return": reverse("reports"),
        "period": period,
        "rows": rows,
        "totals": counts_for(access.attendances(user, period).filter(enrollment=member)),
        "legend": legend + " Tanda — berarti nilai belum tersedia atau komponennya belum lengkap.",
    }


@report_access
@require_GET
def preview(request, period_id, pk):
    return render(request, "academy/report.html", report_context(request, period_id, pk))


@report_access
@require_GET
def download(request, period_id, pk):
    report = report_context(request, period_id, pk)
    return FileResponse(
        build_pdf(report),
        as_attachment=True,
        filename=f"Rapor-{period_id}-{pk}.pdf",
        content_type="application/pdf",
    )
