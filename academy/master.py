from dataclasses import dataclass

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count, Prefetch
from django.db.models.deletion import ProtectedError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from accounts.auth import admin_required
from accounts.forms import AccountForm
from accounts.models import User

from . import access
from .forms import ClassroomForm, SemesterForm, StudentForm, SubjectForm, TeacherForm, YearForm
from .lists import Listing, selected_year
from .models import (
    AcademicYear,
    AssessmentPolicy,
    Classroom,
    Enrollment,
    Semester,
    Student,
    record_activity,
)


@dataclass(frozen=True)
class Module:
    title: str
    label: str
    symbol: str
    form: type
    columns: tuple
    search: tuple
    prompt: str

    @property
    def model(self):
        return self.form._meta.model


MODULES = {
    "siswa": Module(
        "Data Siswa",
        "Siswa",
        "users-round",
        StudentForm,
        ("Nama Siswa", "NIS", "Jenis Kelamin", "Kelas", "Status"),
        ("name", "nis"),
        "Cari nama atau NIS…",
    ),
    "guru": Module(
        "Data Guru",
        "Guru",
        "contact-round",
        TeacherForm,
        ("Nama Guru", "NIP / ID", "Jenis Kelamin", "Kontak", "Status"),
        ("name", "code"),
        "Cari nama atau NIP…",
    ),
    "kelas": Module(
        "Data Kelas",
        "Kelas",
        "school",
        ClassroomForm,
        ("Nama Kelas", "Tingkat", "Tahun Ajaran", "Wali Kelas", "Siswa"),
        ("name", "homeroom__name"),
        "Cari kelas atau wali kelas…",
    ),
    "mata-pelajaran": Module(
        "Mata Pelajaran",
        "Mata Pelajaran",
        "book-open",
        SubjectForm,
        ("Mata Pelajaran", "Kode", "Keterangan"),
        ("code", "name"),
        "Cari kode atau nama…",
    ),
    "tahun-ajaran": Module(
        "Tahun & Semester",
        "Tahun Ajaran",
        "calendar-range",
        YearForm,
        ("Tahun Ajaran", "Jumlah Semester", "Jumlah Kelas"),
        ("name",),
        "Cari tahun ajaran…",
    ),
    "semester": Module(
        "Tahun & Semester",
        "Semester",
        "calendar-range",
        SemesterForm,
        ("Semester", "Tahun Ajaran", "Mulai", "Selesai", "Status"),
        ("name", "year__name"),
        "Cari semester atau tahun…",
    ),
    "pengguna": Module(
        "Akun Pengguna",
        "Akun",
        "user-round-cog",
        AccountForm,
        ("Nama", "Username", "Email", "Peran", "Status"),
        ("username", "email", "first_name", "last_name", "student__name", "teacher__name"),
        "Cari akun pengguna…",
    ),
}


def module_config(key):
    if key not in MODULES:
        raise Http404
    return MODULES[key]


def master_context(request, module):
    config = module_config(module)
    year = selected_year(request, access.current_period(request))
    year_query = f"?tahun={year.pk}" if year and module in ("siswa", "kelas") else ""
    return {
        "title": config.title,
        "section": "tahun-ajaran" if module == "semester" else module,
        "module": module,
        "config": config,
        "year": year,
        "year_query": year_query,
        "period_return": reverse("master", args=[module]),
    }


def get_listing(request, module, config, year):
    table = Listing(request, config.model.objects.all(), config.search, config.prompt)
    if module in ("siswa", "kelas"):
        table.select(
            "tahun",
            "Tahun ajaran",
            AcademicYear.objects.values_list("pk", "name"),
            default=year.pk if year else "",
        )
    if module == "siswa":
        memberships = Enrollment.objects.filter(year=year).select_related("classroom")
        table.items = table.items.prefetch_related(
            Prefetch("enrollments", memberships, to_attr="memberships")
        )
        classes = Classroom.objects.filter(year=year).values_list("pk", "name")
        room = table.select("kelas", "Semua kelas", [("none", "Tanpa kelas"), *classes])
        if room == "none":
            table.items = table.items.exclude(enrollments__year=year) if year else table.items
        elif room:
            table.items = table.items.filter(enrollments__classroom_id=room)
    if module == "kelas":
        table.items = (
            table.items.filter(year=year)
            .select_related("year", "homeroom")
            .annotate(student_count=Count("enrollments"))
        )
    if module == "tahun-ajaran":
        table.items = table.items.annotate(
            semester_count=Count("semesters", distinct=True),
            room_count=Count("classrooms", distinct=True),
        )
    if module == "semester":
        table.items = table.items.select_related("year")
    if module == "pengguna":
        table.items = table.items.select_related("teacher", "student")
        table.select("peran", "Semua peran", User.Role.choices, "role")
    if module in ("siswa", "guru", "pengguna"):
        table.select(
            "status",
            "Semua status",
            [(1, "Aktif"), (0, "Nonaktif")],
            "is_active" if module == "pengguna" else "active",
        )
    return table


@admin_required
@require_GET
def master_list(request, module):
    context = master_context(request, module)
    table = get_listing(request, module, context["config"], context["year"])
    return render(request, "academy/master.html", {**context, "table": table, "page": table.page()})


def form_for(request, module, config, year, instance):
    params = {"instance": instance}
    if module == "siswa":
        params["year"] = year
    if module == "pengguna":
        params["actor"] = request.user
    if module in ("kelas", "semester") and not instance:
        params["initial"] = {"year": year}
    return config.form(request.POST if request.method == "POST" else None, **params)


@admin_required
@sensitive_post_parameters()
@require_http_methods(["GET", "POST"])
def master_edit(request, module, pk=None):
    context = master_context(request, module)
    config = context["config"]
    listing = context["period_return"]
    cancel = listing + context["year_query"]
    action = "Ubah" if pk else "Tambah"
    with transaction.atomic():
        items = config.model.objects.all()
        if request.method == "POST":
            if module == "semester":
                # Serialize interval validation and activation changes, even for a new term.
                list(AcademicYear.objects.select_for_update().order_by("pk"))
            items = items.select_for_update()
        instance = get_object_or_404(items, pk=pk) if pk else None
        form = form_for(request, module, config, context["year"], instance)
        if request.method == "POST" and form.is_valid():
            try:
                with transaction.atomic():
                    obj = form.save()
                    if isinstance(obj, Student):
                        form.save_enrollment(obj)
                    message = f"{config.label} {'diperbarui' if pk else 'ditambahkan'}"
                    record_activity(request.user, message, obj)
            except ProtectedError:
                form.add_error(
                    None,
                    "Penempatan ini sudah memiliki nilai atau presensi. Riwayat harus dipertahankan.",
                )
            except ValidationError as exc:
                form.add_error(None, exc.messages)
            except IntegrityError:
                form.add_error(
                    None, "Data sudah digunakan atau tidak sesuai. Periksa kembali isian."
                )
            else:
                if isinstance(obj, Semester) and obj.active:
                    request.session["period_id"] = obj.pk
                if isinstance(obj, Classroom):
                    cancel = f"{listing}?tahun={obj.year_id}"
                messages.success(request, f"{message}.")
                return redirect(cancel)
    return render(
        request,
        "academy/editor.html",
        {
            **context,
            "form": form,
            "cancel": cancel,
            "heading": f"{action} {config.label}",
            "symbol": config.symbol,
        },
    )


@admin_required
@require_POST
def master_delete(request, module, pk):
    context = master_context(request, module)
    config = context["config"]
    try:
        with transaction.atomic():
            obj = get_object_or_404(config.model.objects.select_for_update(), pk=pk)
            if isinstance(obj, User) and (
                obj.pk == request.user.pk or obj.demo_access or obj.is_superuser
            ):
                raise ValidationError(
                    "Akun sendiri, akun demo, dan administrator utama tidak dapat dihapus."
                )
            if isinstance(obj, Student):
                obj.enrollments.all().delete()
            if isinstance(obj, Semester):
                AssessmentPolicy.objects.filter(semester=obj).delete()
            record_activity(request.user, f"{config.label} dihapus", obj)
            obj.delete()
    except ProtectedError:
        messages.error(
            request,
            "Data ini masih digunakan. Lepas relasi yang tidak diperlukan atau nonaktifkan data agar riwayat tetap tersimpan.",
        )
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
    else:
        messages.success(request, f"{config.label} dihapus.")
    return redirect(context["period_return"] + context["year_query"])
