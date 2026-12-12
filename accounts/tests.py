import secrets

from django.contrib.auth import authenticate
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from .models import User


class AccessTests(TestCase):
    def test_roles_and_identity(self):
        password = secrets.token_urlsafe(20)
        user = User.objects.create_user("Nama", "user@example.org", password, role="admin")
        self.assertTrue(user.password.startswith("argon2$"))
        self.assertEqual(authenticate(username="USER@example.org", password=password), user)
        self.assertEqual(authenticate(username="nama", password=password), user)
        user.is_active = False
        user.save()
        self.assertIsNone(authenticate(username="nama", password=password))
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.create_user("tanpa-siswa", role="student")

    def test_internal_page_requires_login(self):
        self.assertRedirects(
            self.client.get(reverse("profile")),
            "/masuk/?next=/profil/",
            fetch_redirect_response=False,
        )

    def test_login_logout_and_admin_without_data(self):
        password = secrets.token_urlsafe(20)
        User.objects.create_superuser("admin", "admin@example.org", password)
        self.assertEqual(self.client.get("/").status_code, 302)
        invalid = self.client.post(
            "/masuk/", {"username": "admin", "password": secrets.token_urlsafe()}
        )
        self.assertContains(invalid, "tidak sesuai")
        result = self.client.post(
            "/masuk/", {"username": "admin@example.org", "password": password}, follow=True
        )
        self.assertContains(result, "Mulai dengan membuat tahun ajaran")
        self.assertEqual(self.client.get("/keluar/").status_code, 405)
        self.assertRedirects(self.client.post("/keluar/"), "/masuk/")
        self.assertEqual(self.client.get("/").status_code, 302)
