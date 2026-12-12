from datetime import time, timedelta
from decimal import Decimal

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.http import Http404

from academy import access, records, scheduling
from academy.models import Attendance, Course, Grade, Subject

from .base import SchoolCase


class ServiceTests(SchoolCase):
    def test_conflicts_and_atomic_schedule(self):
        fields = dict(
            classroom=self.classroom,
            teacher=self.teacher,
            subject=Subject.objects.create(name="IPA", code="IPA"),
            day=self.today.isoweekday(),
            start=time(7, 40),
            end=time(9),
        )
        with self.assertRaisesMessage(ValidationError, "Kelas ini"):
            scheduling.save_schedule(self.admin, self.period.pk, fields)
        self.assertEqual(Course.objects.count(), 2)
        fields["classroom"] = self.room2
        self.slot2.delete()
        with self.assertRaisesMessage(ValidationError, "Guru ini"):
            scheduling.save_schedule(self.admin, self.period.pk, fields)
        fields["start"] = time(8)
        item = scheduling.save_schedule(self.admin, self.period.pk, fields)
        scheduling.delete_schedule(self.admin, self.period.pk, item.pk)
        self.assertEqual(Course.objects.count(), 2)

    def test_attendance_corrections_and_scopes(self):
        batch = {self.me.pk: "H", self.peer.pk: "A"}
        for invalid in [
            self.today + timedelta(weeks=1),
            self.today - timedelta(days=1),
            self.today - timedelta(weeks=60),
        ]:
            with self.assertRaises(ValidationError):
                records.record_attendance(self.guru, self.period.pk, self.slot.pk, invalid, batch)
        with self.assertRaises(Http404):
            records.record_attendance(self.guru, self.period.pk, self.slot2.pk, self.today, batch)
        with self.assertRaises(PermissionDenied):
            records.record_attendance(self.siswa, self.period.pk, self.slot.pk, self.today, batch)
        with self.assertRaises(ValidationError):
            records.record_attendance(
                self.admin,
                self.period.pk,
                self.slot.pk,
                self.today,
                {**batch, self.outside.pk: "H"},
            )
        self.assertFalse(Attendance.objects.exists())
        records.record_attendance(self.guru, self.period.pk, self.slot.pk, self.today, batch)
        records.record_attendance(
            self.admin, self.period.pk, self.slot.pk, self.today, {**batch, self.me.pk: "I"}
        )
        self.assertEqual(Attendance.objects.count(), 2)
        self.assertEqual(access.attendances(self.siswa, self.period).get().status, "I")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Attendance.objects.create(
                enrollment=self.me, schedule=self.slot, date=self.today, status="H"
            )
        with self.assertRaises(ValidationError):
            scheduling.delete_schedule(self.admin, self.period.pk, self.slot.pk)

    def test_grade_validations_weights_and_ownership(self):
        values = {self.me.pk: (90, 80, 85), self.peer.pk: (82, 75, None)}
        with self.assertRaises(PermissionDenied):
            records.record_grades(self.siswa, self.period.pk, self.course.pk, values)
        with self.assertRaises(Http404):
            records.record_grades(self.guru, self.period.pk, self.course2.pk, values)
        for invalid in [
            {self.outside.pk: (0, 0, 0)},
            {self.peer.pk: (50, 80, 101)},
            {self.me.pk: (None, -1, None)},
        ]:
            with self.assertRaises(ValidationError):
                records.record_grades(
                    self.guru, self.period.pk, self.course.pk, {**values, **invalid}
                )
        self.assertEqual(Grade.objects.count(), 0)
        records.record_grades(self.guru, self.period.pk, self.course.pk, values)
        grade = access.grades(self.siswa, self.period).get()
        self.assertEqual(grade.result, (Decimal("84.25"), "B"))
        self.assertEqual(self.peer.grades.get().result, (None, None))
        self.policy.task = 10
        with self.assertRaises(ValidationError):
            self.policy.full_clean()
        self.policy.delete()
        self.assertEqual(access.grades(self.siswa, self.period).get().result, (None, None))

    def test_dashboards_per_role(self):
        for actor, title in [
            (self.admin, "Total Siswa"),
            (self.guru, "Kelas Saya"),
            (self.siswa, "Rata-rata Nilai"),
        ]:
            self.client.force_login(actor)
            response = self.client.get("/")
            self.assertContains(response, title)
            self.assertContains(response, actor.display_name)
            if actor != self.admin:
                self.assertNotContains(response, "Akun Pengguna")
                self.assertNotContains(response, self.outside.student.name)
