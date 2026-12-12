from datetime import time, timedelta

from django.test import TestCase
from django.utils import timezone

from academy.models import (
    AcademicYear,
    AssessmentPolicy,
    Classroom,
    Course,
    Enrollment,
    Schedule,
    Semester,
    Student,
    Subject,
    Teacher,
)
from accounts.models import User


class SchoolFixture:
    @classmethod
    def create_school(cls):
        cls.today = timezone.localdate()
        cls.year = AcademicYear.objects.create(name="Tahun uji")
        cls.period = Semester.objects.create(
            year=cls.year,
            name="Ganjil",
            start=cls.today - timedelta(days=100),
            end=cls.today + timedelta(days=30),
            active=True,
        )
        cls.policy = AssessmentPolicy.objects.create(
            semester=cls.period, task=20, midterm=35, exam=45, a=85, b=70, c=60
        )
        cls.teacher = Teacher.objects.create(name="Guru Satu")
        cls.other = Teacher.objects.create(name="Guru Lain")
        cls.classroom = Classroom.objects.create(year=cls.year, name="VII A", homeroom=cls.teacher)
        cls.room2 = Classroom.objects.create(year=cls.year, name="VIII A")
        cls.subject = Subject.objects.create(name="Matematika", code="MTK")
        cls.course = Course.objects.create(
            semester=cls.period, classroom=cls.classroom, teacher=cls.teacher, subject=cls.subject
        )
        cls.course2 = Course.objects.create(
            semester=cls.period, classroom=cls.room2, teacher=cls.other, subject=cls.subject
        )
        cls.slot = Schedule.objects.create(
            course=cls.course, day=cls.today.isoweekday(), start=time(7), end=time(8)
        )
        cls.slot2 = Schedule.objects.create(
            course=cls.course2, day=cls.today.isoweekday(), start=time(7), end=time(8)
        )
        cls.members = [
            Enrollment.objects.create(
                year=cls.year,
                classroom=room,
                student=Student.objects.create(name=f"Murid {i}", nis=f"123{i}"),
            )
            for i, room in enumerate([cls.classroom, cls.classroom, cls.room2])
        ]
        cls.me, cls.peer, cls.outside = cls.members
        cls.admin = User.objects.create_user("admin", role="admin")
        cls.guru = User.objects.create_user("guru", role="teacher", teacher=cls.teacher)
        cls.siswa = User.objects.create_user("wali", role="student", student=cls.me.student)


class SchoolCase(SchoolFixture, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.create_school()
