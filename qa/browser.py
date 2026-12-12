"""Run explicitly: python manage.py test qa.browser. Uses a disposable test DB and a real browser."""

import os
import secrets
from io import BytesIO

from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from playwright.sync_api import expect, sync_playwright
from pypdf import PdfReader

from academy.tests.base import SchoolFixture

SIZES = ((1440, 900), (1280, 720), (768, 1024), (375, 812))


class PortalBrowser(SchoolFixture, StaticLiveServerTestCase):
    def setUp(self):
        self.create_school()
        self.passphrase = secrets.token_urlsafe(22)
        for actor in (self.admin, self.siswa, self.guru):
            actor.set_password(self.passphrase)
            actor.save()
        driver = sync_playwright().start()
        self.addCleanup(driver.stop)
        self.browser = driver.chromium.launch(
            executable_path=os.environ.get("CHROMIUM_PATH"), headless=True
        )
        self.addCleanup(self.browser.close)
        self.page = self.browser.new_page(locale="id-ID")
        self.page.set_default_timeout(5000)
        self.errors = []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.page.on(
            "response",
            lambda response: (
                self.errors.append((response.url, response.status))
                if response.status >= 400
                else None
            ),
        )
        self.visit("/masuk/")

    def tearDown(self):
        self.page.close()
        self.assertEqual(self.errors, [])

    def visit(self, path):
        response = self.page.goto(self.live_server_url + path)
        self.assertEqual(response.status, 200, path)

    def login(self, actor):
        self.page.fill("#id_username", actor.username)
        self.page.fill("#id_password", self.passphrase)
        self.page.click("button.sign-in")
        expect(self.page.locator("h1")).to_have_text("Dashboard")

    def logout(self):
        self.page.click(".account-menu summary")
        self.page.click(".account-menu .logout-button")
        expect(self.page.locator("#sign-out")).to_be_visible()
        self.page.click("#sign-out [type=submit]")
        expect(self.page.locator("button.sign-in")).to_be_visible()

    def check_widths(self):
        for width, height in SIZES:
            self.page.set_viewport_size({"width": width, "height": height})
            self.page.wait_for_function("() => document.fonts.status === 'loaded'")
            self.assertLessEqual(
                self.page.evaluate("document.documentElement.scrollWidth"), width, self.page.url
            )
            if self.page.locator("#sidebar").count():
                if width < 981:
                    expect(self.page.locator("#sidebar")).to_be_hidden()
                else:
                    expect(self.page.locator("#sidebar")).to_be_visible()
        self.page.set_viewport_size({"width": 1440, "height": 900})

    def test_navigation_and_crud(self):
        page = self.page
        self.check_widths()
        page.click("[data-dialog=help]")
        expect(page.locator("#help")).to_be_visible()
        page.keyboard.press("Escape")
        page.click("[data-dialog=forgot]")
        page.click("#forgot .btn")
        page.click("[data-password]")
        expect(page.locator("#id_password")).to_have_attribute("type", "text")
        page.click("[data-password]")
        self.login(self.admin)
        self.check_widths()
        links = page.locator("#sidebar nav a").evaluate_all("links => links.map(e => e.pathname)")
        self.assertGreaterEqual(len(links), 12)
        for path in links:
            self.visit(path)
            self.check_widths()
            if path.startswith("/data/") or path == "/jadwal/":
                self.visit(path + "baru/")
                self.check_widths()
        self.visit("/data/mata-pelajaran/")
        page.click(".page-head a")
        page.fill("#id_code", "UJI")
        page.fill("#id_name", "Mapel Baru")
        page.click(".editor button[type=submit]")
        expect(page.locator("table")).to_contain_text("Mapel Baru")
        page.click('[aria-label="Ubah Mapel Baru"]')
        page.fill("#id_name", "Mapel Diubah")
        page.click(".editor button[type=submit]")
        page.click('[aria-label="Hapus Mapel Diubah"]')
        page.click("#confirm-delete .btn.danger")
        expect(page.locator("table")).not_to_contain_text("Mapel Diubah")
        page.set_viewport_size({"width": 375, "height": 812})
        page.click("#menu-toggle")
        page.click('#sidebar a[href="/data/siswa/"]')
        page.fill("#search", self.me.student.nis)
        page.click(".filter-action")
        expect(page.locator("tbody tr")).to_have_count(1)
        page.click("#menu-toggle")
        page.keyboard.press("Escape")
        expect(page.locator("#sidebar")).to_be_hidden()
        self.logout()

    def test_teacher_to_student_on_mobile(self):
        page = self.page
        self.login(self.guru)
        for path in (
            "/",
            "/profil/",
            "/kelas-saya/",
            "/jadwal/",
            "/presensi/",
            "/presensi/jadwal/",
            "/nilai/",
            "/nilai/riwayat/",
        ):
            self.visit(path)
            self.check_widths()
        self.visit("/presensi/")
        page.click(".page-head .btn.primary")
        page.click(".data-table .btn")
        self.check_widths()
        page.set_viewport_size({"width": 375, "height": 812})
        page.click("[data-all-present]")
        page.locator(".status-options").nth(1).locator(".status-I").click()
        page.click(".save-bar button")
        expect(page.locator(".data-table")).to_contain_text("Izin")
        self.visit("/nilai/")
        page.click(".data-table .btn")
        self.check_widths()
        page.set_viewport_size({"width": 375, "height": 812})
        for key, value in [("task", "90"), ("midterm", "80"), ("exam", "85")]:
            page.fill(f'[name="g{self.me.pk}-{key}"]', value)
        expect(page.locator("[data-final]").first).to_have_text("84,25")
        page.click(".save-bar button")
        expect(page.locator(".toast")).to_contain_text("disimpan")
        self.logout()
        self.login(self.siswa)
        for path in ("/", "/profil/", "/jadwal/", "/presensi/", "/nilai/", "/rapor/"):
            self.visit(path)
            self.check_widths()
            self.assertNotIn(self.peer.student.name, page.locator("#content").inner_text())
        expect(page.locator(".report-table")).to_contain_text("84,25")
        with page.expect_download() as event:
            page.click(".report-actions a.primary")
        doc = PdfReader(event.value.path())
        self.assertIn("84,25", doc.pages[0].extract_text())
        page.evaluate("window.print = () => { window.printRequested = true; }")
        page.click("[data-print]")
        self.assertTrue(page.evaluate("window.printRequested"))
        page.emulate_media(media="print")
        printed = PdfReader(BytesIO(page.pdf(format="A4")))
        text = printed.pages[0].extract_text()
        self.assertIn(self.me.student.name, text)
        self.assertNotIn("Unduh PDF", text)
