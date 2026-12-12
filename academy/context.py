from django.conf import settings
from django.utils import timezone
from django.utils.functional import SimpleLazyObject

from . import access
from .models import Activity

# Entries are (active section, icon, title, URL). Authorization is enforced separately in each view.
HOME = ("dashboard", "layout-dashboard", "Dashboard", "/")
MASTER = [
    ("siswa", "users-round", "Data Siswa", "/data/siswa/"),
    ("guru", "contact-round", "Data Guru", "/data/guru/"),
    ("kelas", "school", "Data Kelas", "/data/kelas/"),
    ("mata-pelajaran", "book-open", "Mata Pelajaran", "/data/mata-pelajaran/"),
    ("tahun-ajaran", "calendar-range", "Tahun & Semester", "/data/tahun-ajaran/"),
]
LESSONS = [
    ("jadwal", "calendar-days", "Jadwal Pelajaran", "/jadwal/"),
    ("presensi", "clipboard-check", "Presensi", "/presensi/"),
    ("nilai", "notebook-pen", "Nilai", "/nilai/"),
]
REPORT = ("rapor", "file-text", "Rapor Akademik", "/rapor/")
PROFILE = ("profile", "user-round", "Profil Saya", "/profil/")


def navigation(user):
    if user.is_admin:
        return [
            ("", [HOME]),
            ("Data Master", MASTER),
            ("Akademik", [*LESSONS, REPORT]),
            (
                "Sistem",
                [
                    ("pengguna", "user-round-cog", "Akun Pengguna", "/data/pengguna/"),
                    ("kebijakan", "settings-2", "Pengaturan Nilai", "/nilai/kebijakan/"),
                ],
            ),
        ]
    if user.is_teacher:
        return [
            ("", [HOME]),
            ("Akademik", [("kelas-saya", "school", "Kelas Saya", "/kelas-saya/"), *LESSONS]),
            ("Akun", [PROFILE]),
        ]
    return [("", [HOME]), ("Akademik", [*LESSONS, REPORT]), ("Akun", [PROFILE])]


def recent_info(user, period):
    if user.is_student:
        grade = access.grades(user, period).order_by("-updated_at").first()
        attendance = access.attendances(user, period).order_by("-updated_at").first()
        items = []
        if grade:
            items.append(("Nilai terakhir diperbarui", grade.updated_at))
        if attendance:
            items.append(("Presensi terakhir dicatat", attendance.updated_at))
        return sorted(items, key=lambda item: item[1], reverse=True)
    items = Activity.objects.all()
    if user.is_teacher:
        items = items.filter(actor=user)
    return items.values_list("summary", "created_at")[:4]


def school(request):
    context = {"demo": settings.DEMO, "today": timezone.localdate()}
    user = getattr(request, "user", None)
    if user and user.is_authenticated:
        period = access.current_period(request)
        context.update(
            menu=navigation(user),
            period=period,
            periods=access.periods(user),
            info=SimpleLazyObject(lambda: recent_info(user, period)),
        )
    return context
