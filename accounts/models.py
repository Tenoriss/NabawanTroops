from django.contrib.auth.models import AbstractUser, UserManager
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower
from django.utils.crypto import salted_hmac


class SchoolUserManager(UserManager):
    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields["role"] = User.Role.ADMIN
        return super().create_superuser(username, email, password, **extra_fields)


class User(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = "admin", "Administrator"
        TEACHER = "teacher", "Guru"
        STUDENT = "student", "Siswa / Wali"

    username = models.CharField(
        "Username",
        max_length=80,
        unique=True,
        validators=[
            RegexValidator(r"\A[a-zA-Z0-9._+-]+\Z", "Gunakan huruf, angka, titik, _, + atau -.")
        ],
    )
    email = models.EmailField("Email", blank=True)
    role = models.CharField("Peran", max_length=12, choices=Role)
    teacher = models.OneToOneField(
        "academy.Teacher",
        models.PROTECT,
        null=True,
        blank=True,
        related_name="user",
        verbose_name="Guru terkait",
    )
    student = models.ForeignKey(
        "academy.Student",
        models.PROTECT,
        null=True,
        blank=True,
        related_name="users",
        verbose_name="Siswa terkait",
    )
    demo_access = models.BooleanField(default=False, editable=False)
    objects = SchoolUserManager()

    class Meta:
        ordering = ["username"]
        constraints = [
            models.UniqueConstraint(Lower("username"), name="unique_username_ci"),
            models.UniqueConstraint(Lower("email"), condition=~Q(email=""), name="unique_email_ci"),
            models.CheckConstraint(
                condition=(
                    Q(role="admin", teacher__isnull=True, student__isnull=True)
                    | Q(role="teacher", teacher__isnull=False, student__isnull=True)
                    | Q(role="student", teacher__isnull=True, student__isnull=False)
                ),
                name="valid_role_assignment",
            ),
        ]

    @property
    def display_name(self):
        if self.teacher_id:
            return self.teacher.name
        if self.student_id:
            return self.student.name
        return self.get_full_name() or self.username

    @property
    def is_admin(self):
        return self.role == self.Role.ADMIN

    @property
    def is_teacher(self):
        return self.role == self.Role.TEACHER

    @property
    def is_student(self):
        return self.role == self.Role.STUDENT

    def _get_session_auth_hash(self, secret=None):
        # Changing the linked pupil, the teaching assignment or role invalidates old sessions.
        return salted_hmac(
            "accounts.User.session",
            f"{self.password}:{self.role}:{self.teacher_id}:{self.student_id}:{self.is_active}",
            secret=secret,
            algorithm="sha256",
        ).hexdigest()
