from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_http_methods

from accounts.auth import admin_required, teaching_required

from . import access, records
from .forms import PolicyForm, ScoresForm
from .lists import Listing
from .models import AssessmentPolicy, Semester, record_activity


@admin_required
@require_http_methods(["GET", "POST"])
def policy(request):
    period = access.current_period(request)
    data = request.POST if request.method == "POST" else None
    context = {"title": "Pengaturan Nilai", "section": "kebijakan"}
    if period:
        with transaction.atomic():
            if data is not None:
                period = get_object_or_404(Semester.objects.select_for_update(), pk=period.pk)
            instance = AssessmentPolicy.objects.filter(semester=period).first()
            form = PolicyForm(data, period=period, instance=instance)
            if data is not None and form.is_valid():
                if instance and data.get("approved") != "on":
                    form.add_error(None, "Konfirmasi perubahan bobot dan predikat terlebih dahulu.")
                else:
                    rule = form.save()
                    record_activity(request.user, "Kebijakan nilai semester diperbarui", rule)
                    messages.success(
                        request,
                        "Kebijakan nilai disimpan. Nilai akhir dan predikat telah dihitung ulang.",
                    )
                    return redirect("policy")
            context.update(form=form, editing=bool(instance))
    return render(request, "academy/policy.html", context)


@require_GET
def overview(request):
    user, period = request.user, access.current_period(request)
    if user.is_student:
        return history(request)
    items = access.courses(user, period).annotate(
        graded=Count("grades", distinct=True),
        enrolled=Count("classroom__enrollments", distinct=True),
    )
    table = Listing(
        request,
        items,
        ("subject__name", "classroom__name", "teacher__name"),
        "Cari mata pelajaran, guru, kelas…",
    )
    table.select(
        "kelas",
        "Semua kelas",
        access.classrooms(user, period).values_list("pk", "name"),
        "classroom_id",
    )
    return render(
        request,
        "academy/grades.html",
        {"title": "Nilai", "section": "nilai", "page": table.page(12), "table": table},
    )


@require_GET
def history(request):
    user, period = request.user, access.current_period(request)
    fields = ("course__subject__name", "course__teacher__name")
    if not user.is_student:
        fields += ("enrollment__student__name", "enrollment__student__nis")
    items = (
        access.grades(user, period).order_by("course__subject__name", "id")
        if user.is_student
        else access.grades(user, period).order_by("-updated_at", "id")
    )
    table = Listing(
        request,
        items,
        fields,
        "Cari mata pelajaran atau guru…"
        if user.is_student
        else "Cari siswa, mata pelajaran, guru…",
    )
    if not user.is_student:
        table.select(
            "kelas",
            "Semua kelas",
            access.classrooms(user, period).values_list("pk", "name"),
            "course__classroom_id",
        )
        subjects = (
            access.courses(user, period)
            .order_by("subject__name")
            .values_list("subject_id", "subject__name")
            .distinct()
        )
        table.select("mapel", "Semua mata pelajaran", subjects, "course__subject_id")
    return render(
        request,
        "academy/grades.html",
        {
            "title": "Nilai",
            "section": "nilai",
            "page": table.page(20 if user.is_student else 12),
            "table": table,
            "history": True,
        },
    )


def submitted_scores(request, forms):
    expected = {form.add_prefix(key) for form in forms for key in form.fields}
    submitted = {name for name in request.POST if name.startswith("g")}
    if submitted != expected or any(len(request.POST.getlist(name)) != 1 for name in expected):
        raise ValidationError(
            "Daftar siswa berubah atau tidak sesuai dengan kelas ini. Muat ulang halaman."
        )
    if not all([form.is_valid() for form in forms]):
        raise ValidationError(
            "Periksa nilai yang ditandai. Gunakan angka 0–100 dengan maksimal dua angka desimal."
        )
    return {
        form.member.pk: (
            form.cleaned_data["task"],
            form.cleaned_data["midterm"],
            form.cleaned_data["exam"],
        )
        for form in forms
        if form.has_changed()
    }


@teaching_required
@require_http_methods(["GET", "POST"])
def enter(request, pk):
    period = access.current_period(request)
    course = get_object_or_404(access.courses(request.user, period), pk=pk)
    existing = {
        grade.enrollment_id: grade
        for grade in access.grades(request.user, period).filter(course=course)
    }
    data = request.POST if request.method == "POST" else None
    forms = [
        ScoresForm(data, member, existing.get(member.pk))
        for member in records.roster(course, existing)
    ]
    context = {
        "title": "Nilai",
        "section": "nilai",
        "forms": forms,
        "course": course,
        "period_return": reverse("grades"),
        "version": records.version(existing.values()),
    }
    if data is not None:
        try:
            scores = submitted_scores(request, forms)
            if not scores:
                raise ValidationError("Belum ada perubahan nilai untuk disimpan.")
            total = records.record_grades(
                request.user, period.pk, pk, scores, previous=data.get("version", "")
            )
        except ValidationError as exc:
            context["entry_error"] = exc.messages[0]
            context["version"] = data.get("version", "")
        else:
            messages.success(request, f"Nilai {total} siswa disimpan.")
            return redirect("grade-entry", pk=pk)
    return render(request, "academy/grade_entry.html", context)
