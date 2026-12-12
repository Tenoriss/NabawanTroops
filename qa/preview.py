"""Regression tests for the embedded demo; run with the variables in docs/pengujian.md."""

import os
from unittest import skipUnless

from django.conf import settings
from django.test import Client, TestCase
from django.urls import reverse

from academy.tests.base import SchoolFixture
from accounts.models import User


@skipUnless(settings.PREVIEW and os.getenv("E2B_SANDBOX_ID"), "Requires demo preview settings")
class PreviewLoginTests(SchoolFixture, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.create_school()
        User.objects.filter(pk__in=[cls.admin.pk, cls.guru.pk, cls.siswa.pk]).update(
            demo_access=True
        )
        cls.origin = f"https://{os.getenv('PORT', '8000')}-{os.environ['E2B_SANDBOX_ID']}.e2b.app"

    def setUp(self):
        # Simulate TLS termination and an internal Host differing from the public Origin.
        self.client = Client(enforce_csrf_checks=True, HTTP_X_FORWARDED_PROTO="https")

    def test_preview_round_trip_for_all_roles(self):
        for actor in (self.admin, self.guru, self.siswa):
            with self.subTest(role=actor.role):
                page = self.client.get(reverse("login"))
                self.assertContains(page, "panel.js")
                self.assertEqual(list(page.cookies), [settings.SESSION_COOKIE_NAME])
                cookie = page.cookies[settings.SESSION_COOKIE_NAME]
                self.assertTrue(cookie["secure"] and cookie["httponly"])
                self.assertEqual(cookie["samesite"], "None")
                self.assertIn("Partitioned", cookie.output())
                response = self.client.post(
                    reverse("login-demo"),
                    {"role": actor.role, "csrfmiddlewaretoken": str(page.context["csrf_token"])},
                    HTTP_ORIGIN=self.origin,
                )
                self.assertEqual(response.status_code, 302)
                dashboard = self.client.get(reverse("dashboard"))
                self.assertEqual(dashboard.context["user"], actor)
                result = self.client.post(
                    reverse("logout"),
                    {"csrfmiddlewaretoken": str(dashboard.context["csrf_token"])},
                    HTTP_ORIGIN=self.origin,
                )
                self.assertEqual(result.status_code, 302)
                self.assertEqual(self.client.get(reverse("dashboard")).status_code, 302)

    def test_missing_session_and_invalid_submissions_are_not_authenticated(self):
        login = self.client.get(reverse("login"))
        token = str(login.context["csrf_token"])
        for origin, value in [("https://8000-other.e2b.app", token), (self.origin, "")]:
            with self.assertLogs("config.errors", level="WARNING"):
                response = self.client.post(
                    reverse("login-demo"),
                    {"role": "admin", "csrfmiddlewaretoken": value},
                    HTTP_ORIGIN=origin,
                )
            self.assertContains(response, "Muat ulang halaman masuk", status_code=403)
            self.assertEqual(self.client.get(reverse("dashboard")).status_code, 302)

    def test_embedded_demo_without_cookies(self):
        for actor in (self.admin, self.guru, self.siswa):
            with self.subTest(role=actor.role):
                start = self.client.get(reverse("start-panel"))
                self.assertFalse(start.cookies)
                self.assertIn("no-store", start["Cache-Control"])
                grant = start.json()
                response = self.client.post(
                    reverse("login-demo"),
                    {"role": actor.role, "csrfmiddlewaretoken": grant["csrf"]},
                    HTTP_X_SIAKAD_PANEL=grant["access"],
                    HTTP_ORIGIN=self.origin,
                )
                self.assertEqual(response.status_code, 200)
                self.assertFalse(response.cookies)
                new = response.json()
                self.assertNotEqual(grant["access"], new["access"])
                self.assertEqual(new["redirect"], reverse("dashboard"))
                self.assertEqual(self.client.get(new["redirect"]).status_code, 302)
                previous = self.client.get(new["redirect"], HTTP_X_SIAKAD_PANEL=grant["access"])
                self.assertEqual(previous.status_code, 401)
                dashboard = self.client.get(new["redirect"], HTTP_X_SIAKAD_PANEL=new["access"])
                self.assertEqual(dashboard.context["user"], actor)
                self.assertFalse(dashboard.cookies)
                self.assertNotContains(dashboard, new["access"])
                if actor.is_student:
                    self.assertEqual(
                        self.client.get(
                            "/data/siswa/", HTTP_X_SIAKAD_PANEL=new["access"]
                        ).status_code,
                        403,
                    )
                response = self.client.post(
                    reverse("logout"),
                    {"csrfmiddlewaretoken": str(dashboard.context["csrf_token"])},
                    HTTP_X_SIAKAD_PANEL=new["access"],
                    HTTP_ORIGIN=self.origin,
                )
                self.assertIsNone(response.json()["access"])
                self.assertFalse(response.cookies)
                self.assertEqual(
                    self.client.get("/", HTTP_X_SIAKAD_PANEL=new["access"]).status_code, 401
                )

    def test_panel_keeps_csrf_required(self):
        grant = self.client.get(reverse("start-panel")).json()
        for origin, token in [(self.origin, ""), ("https://other.test", grant["csrf"])]:
            with self.assertLogs("config.errors", level="WARNING"):
                response = self.client.post(
                    reverse("login-demo"),
                    {"role": "admin", "csrfmiddlewaretoken": token},
                    HTTP_X_SIAKAD_PANEL=grant["access"],
                    HTTP_ORIGIN=origin,
                )
            self.assertEqual(response.status_code, 403)

    def test_standalone_session_is_separate_from_panel(self):
        self.client.force_login(self.admin)
        grant = self.client.get(reverse("start-panel")).json()
        dashboard = reverse("dashboard")
        panel = self.client.get(dashboard, HTTP_X_SIAKAD_PANEL=grant["access"])
        self.assertEqual(panel.json()["redirect"], reverse("login") + "?next=/")
        self.assertEqual(self.client.get(dashboard, HTTP_X_SIAKAD_PANEL="").status_code, 401)
        self.assertEqual(self.client.get(dashboard).context["user"], self.admin)
