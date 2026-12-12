from datetime import timedelta
from math import ceil

from django.db.models import Count, Q
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_GET

from . import access
from .models import Activity, Attendance, Classroom, Student, Subject, Teacher
from .templatetags.ui import score


def presence_chart(records, days):
    """Last N dates *with registrations*. No zeroes are imputed on days off."""
    counts = {code: Count("id", filter=Q(status=code)) for code in Attendance.Status.values}
    daily = list(records.values("date").annotate(**counts).order_by("-date")[:days])[::-1]
    if not daily:
        return None
    totals = {key: sum(row[key] for row in daily) for key in counts}
    rates = [100 * row["H"] / sum(row[k] for k in counts) for row in daily]
    step = max(5, ceil((100 - min(rates)) / 20) * 5)
    labels = [100 - n * step for n in range(5)]
    points, ticks, path = [], [], []
    previous_y = 0
    for n, (row, rate) in enumerate(zip(daily, rates, strict=True)):
        x = round(n * 560 / (len(daily) - 1)) if len(daily) > 1 else 280
        y = round((100 - rate) / (step * 4) * 150)
        if not points:
            path.append(f"M{x},{y}")
        else:
            mid = round((points[-1][0] + x) / 2)
            path.append(f"C{mid},{previous_y} {mid},{y} {x},{y}")
        previous_y = y
        points.append((x, y, row["date"], round(rate, 1)))
    n_ticks = min(7, len(points))
    if n_ticks == 1:
        ticks = [points[0][2]]
    else:
        ticks = [points[round(n * (len(points) - 1) / (n_ticks - 1))][2] for n in range(n_ticks)]
    return {
        "path": " ".join(path),
        "points": points,
        "ticks": ticks,
        "labels": labels,
        "percent": round(100 * totals["H"] / sum(totals.values()), 1),
        "counts": [(code, status, totals[code]) for code, status in Attendance.Status.choices],
    }


def next_lessons(schedules, period, now):
    if not period or period.end < now.date():
        return None, []
    first = max(now.date(), period.start)
    days = set(schedules.order_by().values_list("day", flat=True).distinct())
    for n in range(8):
        when = first + timedelta(days=n)
        if when.isoweekday() not in days or when > period.end:
            continue
        lessons = schedules.filter(day=when.isoweekday())
        if when == now.date():
            lessons = lessons.filter(end__gt=now.time())
        upcoming = list(lessons[:4])
        if upcoming:
            return when, upcoming
    return None, []


def metric(label, number, icon, color, url):
    return {"label": label, "value": number, "icon": icon, "color": color, "url": url}


def admin_summary(user, period):
    classes = Classroom.objects.all()
    if period:
        classes = classes.filter(year=period.year)
    return {
        "metrics": [
            metric("Total Siswa", Student.objects.count(), "users-round", "blue", "/data/siswa/"),
            metric("Total Guru", Teacher.objects.count(), "contact-round", "teal", "/data/guru/"),
            metric("Total Kelas", classes.count(), "school", "violet", "/data/kelas/"),
            metric(
                "Mata Pelajaran",
                Subject.objects.count(),
                "book-open",
                "amber",
                "/data/mata-pelajaran/",
            ),
        ],
        "activity": Activity.objects.select_related("actor__teacher", "actor__student")[:5],
    }


def teacher_summary(user, period, schedules, today):
    classes = access.classrooms(user, period)
    courses = access.courses(user, period)
    pending = []
    if period and period.start <= today <= period.end:
        pending = schedules.filter(day=today.isoweekday()).exclude(attendances__date=today)
    return {
        "metrics": [
            metric("Kelas Saya", classes.count(), "school", "blue", "/kelas-saya/"),
            metric(
                "Mata Pelajaran",
                courses.order_by().values("subject").distinct().count(),
                "book-open",
                "teal",
                "/nilai/",
            ),
            metric("Sesi per Minggu", schedules.count(), "calendar-days", "violet", "/jadwal/"),
            metric("Presensi Tertunda", len(pending), "clipboard-check", "amber", "/presensi/"),
        ],
        "pending": pending,
        "classes": classes,
    }


def student_summary(user, period, attendance):
    member = access.enrollments(user, period).first()
    grades = list(access.grades(user, period).order_by("-updated_at"))
    values = [g.result[0] for g in grades if g.result[0] is not None]
    total = attendance.count()
    return {
        "metrics": [
            metric("Kelas", member.classroom.name if member else "—", "school", "blue", "/profil/"),
            metric(
                "Mata Pelajaran",
                access.courses(user, period).count(),
                "book-open",
                "teal",
                "/jadwal/",
            ),
            metric(
                "Kehadiran",
                f"{score(round(100 * attendance.filter(status='H').count() / total, 1))}%"
                if total
                else "—",
                "clipboard-check",
                "violet",
                "/presensi/",
            ),
            metric(
                "Rata-rata Nilai",
                score(sum(values) / len(values)) if values else "—",
                "notebook-pen",
                "amber",
                "/nilai/",
            ),
        ],
        "member": member,
        "latest_grades": grades[:5],
        "complete_grades": len(values),
    }


@require_GET
def dashboard(request):
    user, now = request.user, timezone.localtime()
    period = access.current_period(request)
    schedules = access.schedules(user, period)
    attendance = access.attendances(user, period)
    days = {"7": 7, "14": 14, "30": 30}.get(request.GET.get("days"), 7)
    upcoming_date, upcoming = next_lessons(schedules, period, now)
    if user.is_admin:
        details = admin_summary(user, period)
    elif user.is_teacher:
        details = teacher_summary(user, period, schedules, now.date())
    else:
        details = student_summary(user, period, attendance)
    return render(
        request,
        "academy/dashboard.html",
        {
            "title": "Dashboard",
            "section": "dashboard",
            "days": days,
            "chart": presence_chart(attendance, days),
            "first_name": user.display_name.split()[0],
            "upcoming_date": upcoming_date,
            "upcoming": upcoming,
            **details,
        },
    )
