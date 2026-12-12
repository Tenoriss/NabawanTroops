"""Exercise the embedded demo without popup permissions or pre-existing cookies."""

import os
from unittest import skipUnless

from django.conf import settings
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.test import override_settings
from playwright.sync_api import expect, sync_playwright
from pypdf import PdfReader

from academy.tests.base import SchoolFixture
from accounts.models import User

PREVIEW_ORIGIN = "https://preview.test"


@skipUnless(settings.PREVIEW, "Run in isolated demo preview mode")
@override_settings(CSRF_TRUSTED_ORIGINS=[PREVIEW_ORIGIN])
class EmbeddedPanelTests(SchoolFixture, StaticLiveServerTestCase):
    def proxy(self, route):
        # Terminate HTTPS locally, like the preview proxy, without forwarding any cookies.
        path = route.request.url.removeprefix(PREVIEW_ORIGIN)
        headers = route.request.all_headers()
        for key in ("cookie", "host", "content-length", "accept-encoding"):
            headers.pop(key, None)
        headers["x-forwarded-proto"] = "https"
        response = route.fetch(url=self.live_server_url + path, headers=headers, max_redirects=0)
        headers = response.headers
        headers.pop("set-cookie", None)
        route.fulfill(response=response, headers=headers)

    def test_demo_inside_frame(self):
        self.create_school()
        User.objects.filter(pk__in=[self.admin.pk, self.guru.pk, self.siswa.pk]).update(
            demo_access=True
        )
        with sync_playwright() as driver:
            browser = driver.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"))
            page = browser.new_page(locale="id-ID")
            page.set_default_timeout(5000)
            frame_html = (
                '<iframe sandbox="allow-forms allow-scripts allow-same-origin allow-downloads" '
                f'src="{PREVIEW_ORIGIN}/masuk/?next=/" width="775" height="700"></iframe>'
            )
            page.route(
                "https://container.test/",
                lambda route: route.fulfill(content_type="text/html", body=frame_html),
            )
            page.route(PREVIEW_ORIGIN + "/**", self.proxy)
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.goto("https://container.test/")
            panel = page.frame_locator("iframe")
            for role in ["admin", "teacher", "student"]:
                button = panel.locator(f'.demo-roles button[value="{role}"]')
                expect(button).to_be_in_viewport()
                self.assertFalse(page.context.cookies(PREVIEW_ORIGIN))
                button.click()
                expect(panel.locator(".topbar h1")).to_have_text("Dashboard")
                panel.locator("#menu-toggle").click()
                if role == "admin":
                    panel.locator('#sidebar a[href="/data/siswa/"]').click()
                    expect(panel.locator(".topbar h1")).to_have_text("Data Siswa")
                    panel.locator("#search").fill(self.me.student.nis)
                    panel.locator(".filter-action").click()
                    expect(panel.locator("tbody tr")).to_have_count(1)
                    panel.locator("body").evaluate("() => history.back()")
                    expect(panel.locator("tbody tr")).to_have_count(len(self.members))
                    panel.locator(".account-menu summary").click()
                    panel.locator(".account-menu a").click()
                    panel.locator("#id_first_name").fill("Admin Uji")
                    panel.get_by_role("button", name="Simpan profil").click()
                    expect(panel.locator(".profile-heading h2")).to_have_text("Admin Uji")
                elif role == "teacher":
                    panel.locator('#sidebar a[href="/presensi/"]').click()
                    panel.locator(".page-head .btn").click()
                    panel.locator(".data-table .btn").click()
                    panel.locator("[data-all-present]").click()
                    panel.locator(".save-bar button").click()
                    expect(panel.locator(".data-table tbody tr")).to_have_count(2)
                else:
                    panel.locator('#sidebar a[href="/presensi/"]').click()
                    expect(panel.locator(".data-table tbody tr")).to_have_count(1)
                    expect(panel.locator(".data-table")).to_contain_text("Hadir")
                    panel.locator("#menu-toggle").click()
                    panel.locator('#sidebar a[href="/rapor/"]').click()
                    expect(panel.locator(".report-details")).to_contain_text(self.me.student.name)
                    with page.expect_download() as download:
                        panel.locator(".report-actions a.primary").click()
                    report = PdfReader(download.value.path()).pages[0].extract_text()
                    self.assertIn(self.me.student.nis, report)
                    self.assertNotIn(self.peer.student.name, report)
                panel.locator(".account-menu summary").click()
                panel.locator(".account-menu .logout-button").click()
                panel.locator("#sign-out button[type=submit]").click()
                expect(panel.locator(".demo-roles")).to_be_visible()
            self.assertEqual(len(page.context.pages), 1)
            self.assertFalse(errors)
            browser.close()
