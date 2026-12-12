from datetime import timedelta
from decimal import Decimal
from io import BytesIO

from django.urls import reverse
from pypdf import PdfReader

from academy.models import (
    AcademicYear,
    AssessmentPolicy,
    Attendance,
    Classroom,
    Course,
    Enrollment,
    Grade,
    Semester,
    Subject,
)
from academy.records import record_attendance, record_grades

from .base import SchoolCase


class LearningTests(SchoolCase):
    def setUp(self):
        self.presence_url = (
            reverse("take-attendance", args=[self.slot.pk]) + f"?tanggal={self.today.isoformat()}"
        )
        self.grade_url = reverse("grade-entry", args=[self.course.pk])
        self.report_url = reverse("report", args=[self.period.pk, self.me.pk])

    def test_teacher_attendance_admin_correction_and_student_history(self):
        self.client.force_login(self.guru)
        self.assertContains(self.client.get("/presensi/jadwal/"), self.subject.name)
        page = self.client.get(self.presence_url)
        batch = {
            "version": page.context["version"],
            f"s_{self.me.pk}": "I",
            f"s_{self.peer.pk}": "A",
        }
        self.assertContains(
            self.client.post(self.presence_url, {**batch, f"s_{self.outside.pk}": "H"}),
            "tidak valid",
        )
        self.assertFalse(Attendance.objects.exists())
        self.assertEqual(self.client.post(self.presence_url, batch).status_code, 302)
        self.assertContains(self.client.post(self.presence_url, batch), "Data sudah berubah")
        self.client.force_login(self.admin)
        new_page = self.client.get(self.presence_url)
        self.client.post(
            self.presence_url,
            {**batch, "version": new_page.context["version"], f"s_{self.me.pk}": "S"},
        )
        self.assertEqual(Attendance.objects.count(), 2)
        self.client.force_login(self.siswa)
        history = self.client.get("/presensi/")
        self.assertContains(history, "Sakit")
        self.assertEqual(history.context["page"].paginator.count, 1)
        self.assertEqual(history.context["page"][0].status, "S")
        self.assertNotContains(history, "Koreksi")
        self.assertEqual(self.client.post(self.presence_url, batch).status_code, 403)

    def score_data(self):
        data = {"version": self.client.get(self.grade_url).context["version"]}
        for obj, values in [(self.me, ("90", "80", "85")), (self.peer, ("60", "", ""))]:
            for field, value in zip(["task", "midterm", "exam"], values, strict=True):
                data[f"g{obj.pk}-{field}"] = value
        return data

    def test_grade_form_updates_and_ownership(self):
        self.client.force_login(self.guru)
        data = self.score_data()
        self.assertContains(
            self.client.post(self.grade_url, {**data, f"g{self.me.pk}-task": "100.1"}),
            "Periksa nilai",
        )
        self.assertEqual(Grade.objects.count(), 0)
        self.assertEqual(self.client.post(self.grade_url, data).status_code, 302)
        self.assertEqual(self.me.grades.get().result, (Decimal("84.25"), "B"))
        self.assertEqual(self.peer.grades.get().result, (None, None))
        data = self.score_data()
        data[f"g{self.me.pk}-task"] = "100"
        self.assertEqual(self.client.post(self.grade_url, data).status_code, 302)
        self.assertEqual(self.me.grades.get().result, (Decimal("86.25"), "A"))
        self.assertEqual(Grade.objects.count(), 2)
        self.assertContains(self.client.get("/nilai/riwayat/"), "86,25")
        self.client.force_login(self.siswa)
        page = self.client.get("/nilai/")
        self.assertContains(page, "86,25")
        self.assertEqual(page.context["page"].paginator.count, 1)
        self.assertEqual(self.client.post(self.grade_url, data).status_code, 403)
        self.assertEqual(self.client.post("/nilai/kebijakan/", {}).status_code, 403)

    def test_policy_no_defaults_and_recalculation(self):
        self.policy.delete()
        self.client.force_login(self.admin)
        rule = {
            "period_id": self.period.pk,
            "task": 25,
            "midterm": 25,
            "exam": 50,
            "a": 90,
            "b": 80,
            "c": 70,
        }
        record_grades(self.admin, self.period.pk, self.course.pk, {self.me.pk: (40, 80, 100)})
        self.assertContains(
            self.client.post("/nilai/kebijakan/", {**rule, "exam": 40}), "tepat 100%"
        )
        self.assertFalse(AssessmentPolicy.objects.exists())
        self.assertIsNone(self.me.grades.get().result[0])
        self.assertEqual(self.client.post("/nilai/kebijakan/", rule).status_code, 302)
        self.assertEqual(self.me.grades.get().result, (Decimal(80), "B"))
        changed = {**rule, "task": 20, "exam": 55}
        self.assertContains(self.client.post("/nilai/kebijakan/", changed), "Konfirmasi perubahan")
        self.assertEqual(
            self.client.post("/nilai/kebijakan/", {**changed, "approved": "on"}).status_code, 302
        )
        self.assertEqual(self.me.grades.get().result, (Decimal(83), "B"))

    def test_direct_pages_scoped(self):
        self.client.force_login(self.guru)
        for path in (f"/presensi/{self.slot2.pk}/", f"/nilai/{self.course2.pk}/"):
            self.assertEqual(self.client.get(path).status_code, 404)
            self.assertEqual(self.client.post(path, {}).status_code, 404)
        self.assertEqual(self.client.get(self.report_url + "pdf/").status_code, 403)
        self.client.force_login(self.siswa)
        for path in (self.presence_url, self.grade_url, "/presensi/jadwal/", "/nilai/kebijakan/"):
            self.assertEqual(self.client.get(path).status_code, 403)
        for member in (self.peer, self.outside):
            url = reverse("report", args=[self.period.pk, member.pk])
            self.assertEqual(self.client.get(url).status_code, 404)
            self.assertEqual(self.client.get(url + "pdf/").status_code, 404)

    def test_preview_and_pdf_use_same_scoped_records(self):
        record_attendance(
            self.guru,
            self.period.pk,
            self.slot.pk,
            self.today,
            {self.me.pk: "H", self.peer.pk: "I"},
        )
        record_grades(
            self.guru,
            self.period.pk,
            self.course.pk,
            {self.me.pk: (90, 80, 85), self.peer.pk: (1, 2, 3)},
        )
        self.client.force_login(self.siswa)
        self.assertRedirects(self.client.get("/rapor/"), self.report_url)
        preview = self.client.get(self.report_url)
        self.assertContains(preview, "84,25")
        self.assertNotContains(preview, self.peer.student.name)
        for actor in [self.admin, self.siswa]:
            self.client.force_login(actor)
            pdf = self.client.get(self.report_url + "pdf/")
            self.assertEqual(pdf["Content-Type"], "application/pdf")
            self.assertIn("attachment", pdf["Content-Disposition"])
            self.assertIn("no-store", pdf["Cache-Control"])
            document = PdfReader(BytesIO(b"".join(pdf.streaming_content)))
            text = document.pages[0].extract_text()
            for value in [
                self.me.student.name,
                self.me.student.nis,
                self.classroom.name,
                self.period.name,
                self.year.name,
                self.subject.name,
                "84,25",
                "Hadir: 1",
            ]:
                self.assertIn(value, text)
            self.assertNotIn(self.peer.student.name, text)

    def test_switch_archive_period_and_ungraded_report(self):
        old_year = AcademicYear.objects.create(name="Sebelumnya")
        old_period = Semester.objects.create(
            year=old_year,
            name="Lama",
            start=self.today - timedelta(days=400),
            end=self.today - timedelta(days=200),
        )
        old_class = Classroom.objects.create(year=old_year, name="VI")
        old_member = Enrollment.objects.create(
            year=old_year, classroom=old_class, student=self.me.student
        )
        Course.objects.create(
            semester=old_period,
            classroom=old_class,
            teacher=self.other,
            subject=Subject.objects.create(name="Pengetahuan", code="TEST"),
        )
        self.client.force_login(self.siswa)
        self.client.post("/periode/", {"period": old_period.pk})
        report = self.client.get("/rapor/", follow=True)
        self.assertContains(report, "Pengetahuan")
        self.assertNotContains(report, self.subject.name)
        self.assertEqual(report.context["member"], old_member)
        self.assertEqual(
            self.client.get(reverse("report", args=[old_period.pk, self.me.pk])).status_code, 404
        )
        self.assertEqual(
            self.client.get(reverse("report-pdf", args=[old_period.pk, old_member.pk])).status_code,
            200,
        )
