import secrets
from datetime import timedelta

from django.urls import reverse

from academy.models import (
    AcademicYear,
    Classroom,
    Enrollment,
    Grade,
    Schedule,
    Semester,
    Student,
    Subject,
    Teacher,
)
from accounts.models import User

from .base import SchoolCase


class MasterTests(SchoolCase):
    def setUp(self):
        self.client.force_login(self.admin)

    def save(self, key, data, pk=None, suffix=""):
        url = reverse("master-edit", args=[key, pk]) if pk else reverse("master-new", args=[key])
        response = self.client.post(url + suffix, data)
        self.assertEqual(
            response.status_code, 302, response.context and response.context["form"].errors
        )

    def test_crud_all_modules(self):
        password = secrets.token_urlsafe(20)
        self.save("tahun-ajaran", {"name": "Berikutnya"})
        year = AcademicYear.objects.get(name="Berikutnya")
        self.save("tahun-ajaran", {"name": "Tahun Berikutnya"}, year.pk)
        semester = {
            "name": "Semester 1",
            "year": year.pk,
            "start": self.today + timedelta(days=50),
            "end": self.today + timedelta(days=160),
            "make_active": "on",
        }
        self.save("semester", semester)
        term = Semester.objects.get(active=True)
        self.assertNotEqual(term, self.period)
        self.save("semester", {**semester, "name": "Semester Satu"}, term.pk)
        self.save("guru", {"name": "Guru Baru", "active": "on"})
        guru = Teacher.objects.get(name="Guru Baru")
        self.save("guru", {"name": "Guru Baru", "code": "T-003", "active": "on"}, guru.pk)
        room = {"name": "Kelas Baru", "year": year.pk, "homeroom": guru.pk}
        self.save("kelas", room)
        classroom = Classroom.objects.get(year=year)
        self.assertEqual(classroom.homeroom, guru)
        self.save("kelas", {**room, "level": "8"}, classroom.pk)
        student = {
            "name": "Nama Siswa",
            "nis": "A1234",
            "active": "on",
            "classroom": classroom.pk,
            "gender": "P",
        }
        self.save("siswa", student)
        pupil = Student.objects.get(nis="A1234")
        self.assertEqual(pupil.enrollments.get().classroom, classroom)
        self.save("siswa", {**student, "address": "Alamat Uji"}, pupil.pk)
        self.save("mata-pelajaran", {"name": "Pelajaran Baru", "code": "PB"})
        subject = Subject.objects.get(code="PB")
        self.save("mata-pelajaran", {"name": "Bahasa", "code": "PB"}, subject.pk)
        account = {"username": "wali2", "role": "student", "student": pupil.pk, "is_active": "on"}
        self.save("pengguna", {**account, "new_password": password, "confirm_password": password})
        person = User.objects.get(username="wali2")
        self.assertTrue(person.check_password(password))
        self.save("pengguna", {**account, "email": "wali2@example.org"}, person.pk)
        for key, obj in [
            ("pengguna", person),
            ("siswa", pupil),
            ("kelas", classroom),
            ("guru", guru),
            ("semester", term),
            ("tahun-ajaran", year),
            ("mata-pelajaran", subject),
        ]:
            with self.subTest(key=key):
                self.assertEqual(self.client.get(reverse("master", args=[key])).status_code, 200)
                self.assertEqual(
                    self.client.get(reverse("master-edit", args=[key, obj.pk])).status_code, 200
                )
                self.assertEqual(
                    self.client.post(reverse("master-delete", args=[key, obj.pk])).status_code, 302
                )
                self.assertFalse(type(obj).objects.filter(pk=obj.pk).exists())

    def test_master_denied_and_protected(self):
        for account in [self.guru, self.siswa]:
            self.client.force_login(account)
            for path in [
                "/data/siswa/",
                "/data/pengguna/baru/",
                f"/data/kelas/{self.classroom.pk}/hapus/",
                "/jadwal/baru/",
            ]:
                self.assertEqual(self.client.post(path).status_code, 403)
        self.client.force_login(self.admin)
        self.client.post(f"/data/pengguna/{self.admin.pk}/hapus/")
        self.assertTrue(User.objects.filter(pk=self.admin.pk).exists())
        self.client.post(f"/data/kelas/{self.classroom.pk}/hapus/")
        self.assertTrue(Classroom.objects.filter(pk=self.classroom.pk).exists())
        self.assertEqual(self.client.get(f"/data/guru/{self.teacher.pk}/hapus/").status_code, 405)
        response = self.client.post(
            "/data/pengguna/baru/", {"role": "student", "username": "no_student"}
        )
        self.assertContains(response, "Pilih identitas")
        self.assertFalse(User.objects.filter(username="no_student").exists())

    def test_historical_enrollment_and_no_cross_year_updates(self):
        Grade.objects.create(enrollment=self.me, course=self.course, task=99)
        student = self.me.student
        path = f"/data/siswa/{student.pk}/ubah/"
        data = {"name": "Ganti nama", "nis": student.nis, "classroom": self.room2.pk}
        self.assertContains(self.client.post(path, data), "tidak dapat dipindahkan")
        student.refresh_from_db()
        self.assertNotEqual(student.name, data["name"])
        year2 = AcademicYear.objects.create(name="Tahun Baru")
        room = Classroom.objects.create(year=year2, name="Kelas Baru")
        self.save("siswa", {**data, "classroom": room.pk}, student.pk, suffix=f"?tahun={year2.pk}")
        self.assertEqual(Enrollment.objects.filter(student=student).count(), 2)
        self.assertEqual(student.enrollments.get(year=self.year).classroom, self.classroom)

    def test_schedule_crud_and_scope(self):
        data = {
            "subject": self.subject.pk,
            "classroom": self.classroom.pk,
            "teacher": self.teacher.pk,
            "period_id": self.period.pk,
            "day": self.today.isoweekday(),
            "start": "08:00",
            "end": "09:00",
        }
        self.assertEqual(self.client.post("/jadwal/baru/", data).status_code, 302)
        schedule = Schedule.objects.get(start="08:00")
        self.assertEqual(
            self.client.post(f"/jadwal/{schedule.pk}/ubah/", {**data, "end": "10:00"}).status_code,
            302,
        )
        self.assertContains(
            self.client.post("/jadwal/baru/", {**data, "start": "07:59"}), "sudah memiliki jadwal"
        )
        self.assertEqual(self.client.post(f"/jadwal/{schedule.pk}/hapus/").status_code, 302)
        self.assertEqual(Schedule.objects.count(), 2)
        for actor in (self.guru, self.siswa):
            self.client.force_login(actor)
            page = self.client.get("/jadwal/")
            self.assertContains(page, self.teacher.name)
            self.assertNotContains(page, self.other.name)
            self.assertNotContains(page, self.room2.name)
            self.assertEqual(
                self.client.get("/kelas-saya/").status_code, 200 if actor.is_teacher else 403
            )
