import secrets
from io import StringIO

from django.contrib.auth import authenticate
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from academy.models import Activity, Schedule, Semester, Student
from accounts.models import User

from .base import SchoolCase


class AccountSecurityTests(SchoolCase):
    def test_anonymous_requires_login_and_csrf(self):
        for path in [
            "/",
            "/profil/",
            "/presensi/",
            "/nilai/",
            "/data/pengguna/",
            "/jadwal/",
            "/rapor/",
            "/rapor/1/1/pdf/",
        ]:
            result = self.client.get(path)
            self.assertEqual(result.status_code, 302)
            self.assertTrue(result.url.startswith("/masuk/"))
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.admin)
        response = client.post(f"/data/siswa/{self.peer.student_id}/hapus/")
        self.assertContains(response, "Sesi perlu diperbarui", status_code=403)
        self.assertTrue(Student.objects.filter(pk=self.peer.student_id).exists())
        page = client.get("/")
        self.assertIn("no-store", page["Cache-Control"])
        self.assertIn("default-src 'self'", page["Content-Security-Policy"])

    def test_independent_guardian_and_changed_assignment(self):
        parent = User.objects.create_user("wali-lain", role="student", student=self.me.student)
        self.client.force_login(parent)
        self.assertRedirects(
            self.client.get("/rapor/"), reverse("report", args=[self.period.pk, self.me.pk])
        )
        parent.student = self.peer.student
        parent.save()
        # The previous login cannot silently switch to a different linked child.
        self.assertEqual(self.client.get("/profil/").status_code, 302)
        self.client.force_login(parent)
        self.assertEqual(
            self.client.get(reverse("report-pdf", args=[self.period.pk, self.me.pk])).status_code,
            404,
        )

    def test_inactive_teacher_and_student_read_only(self):
        self.client.force_login(self.guru)
        self.teacher.active = False
        self.teacher.save()
        self.assertEqual(self.client.get("/jadwal/").status_code, 302)
        self.client.force_login(self.siswa)
        rejected = self.client.post("/profil/", {"action": "details", "first_name": "Lain"})
        self.assertEqual(rejected.status_code, 403)
        self.assertEqual(self.client.post("/presensi/", {}).status_code, 405)
        self.assertEqual(self.client.post("/nilai/", {}).status_code, 405)
        self.assertEqual(self.client.post("/jadwal/", {}).status_code, 405)
        self.assertEqual(self.client.post("/rapor/", {}).status_code, 405)

    def test_password_change_and_admin_profile(self):
        before, after = secrets.token_urlsafe(18), secrets.token_urlsafe(18)
        self.admin.set_password(before)
        self.admin.save()
        self.client.force_login(self.admin)
        response = self.client.post(
            "/profil/",
            {"action": "details", "first_name": "Petugas", "email": "petugas@example.org"},
            follow=True,
        )
        self.assertContains(response, "Profil berhasil")
        page = self.client.post(
            "/profil/",
            {
                "action": "password",
                "old_password": before,
                "new_password1": after,
                "new_password2": after,
            },
            follow=True,
        )
        self.assertContains(page, "Kata sandi telah diubah")
        self.assertNotContains(page, after)
        self.assertIsNone(authenticate(username=self.admin.username, password=before))
        self.assertEqual(authenticate(username="petugas@example.org", password=after), self.admin)
        self.assertEqual(Activity.objects.filter(actor=self.admin).count(), 2)

    def test_validation_and_escaping(self):
        self.client.force_login(self.admin)
        name = "Laila & <Anak>"
        self.client.post("/data/siswa/baru/", {"name": name, "nis": "Z-111", "active": "on"})
        page = self.client.get("/data/siswa/", {"q": "Z-111"})
        self.assertContains(page, "Laila &amp; &lt;Anak&gt;")
        self.assertNotContains(page, name)
        response = self.client.post("/data/siswa/baru/", {"name": name, "nis": "z-111"})
        self.assertTrue(response.context["form"].errors)
        bad = self.client.post(
            "/data/semester/baru/",
            {
                "name": "Baru",
                "year": self.year.pk,
                "start": self.period.start,
                "end": self.period.end,
                "make_active": "on",
            },
        )
        self.assertContains(bad, "bertumpang tindih")
        self.assertEqual(Semester.objects.get(active=True), self.period)
        self.assertEqual(self.client.get("/data/tidak-ada/").status_code, 404)

    @override_settings(DEMO=False)
    def test_demo_command_refuses_normal_database(self):
        with self.assertRaises(CommandError):
            call_command("seed_demo", stdout=StringIO())
        self.assertEqual(self.client.post("/masuk/demo/", {"role": "admin"}).status_code, 404)
        self.assertEqual(self.client.get("/masuk/panel/").status_code, 404)


class EmptyPagesTests(TestCase):
    def test_new_install_and_unassigned_students(self):
        admin = User.objects.create_user("admin", role="admin")
        self.client.force_login(admin)
        for page in [
            "/",
            "/profil/",
            "/data/siswa/",
            "/data/guru/",
            "/data/kelas/",
            "/data/pengguna/",
            "/data/mata-pelajaran/",
            "/data/tahun-ajaran/",
            "/data/semester/",
            "/jadwal/",
            "/presensi/",
            "/presensi/jadwal/",
            "/nilai/",
            "/nilai/riwayat/",
            "/nilai/kebijakan/",
            "/rapor/",
        ]:
            self.assertEqual(self.client.get(page).status_code, 200, page)
        self.assertFalse(Schedule.objects.exists())
        student = Student.objects.create(name="Siswa Baru", nis="N-1")
        self.client.force_login(User.objects.create_user("baru", role="student", student=student))
        for page in ["/", "/profil/", "/jadwal/", "/nilai/", "/presensi/", "/rapor/"]:
            self.assertEqual(self.client.get(page).status_code, 200, page)
