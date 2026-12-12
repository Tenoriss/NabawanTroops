"""Public error pages do not include exception text, academic data or session context."""

import logging

from django.conf import settings
from django.http import HttpResponse
from django.middleware.csrf import REASON_NO_CSRF_COOKIE
from django.template.loader import render_to_string


def error(status, title, message, *, preview_login=False):
    markup = render_to_string(
        "error.html",
        {"status": status, "title": title, "message": message, "preview_login": preview_login},
    )
    return HttpResponse(markup, status=status)


def bad_request(request, exception):
    return error(
        400, "Permintaan tidak valid", "Muat ulang halaman dan periksa kembali isian Anda."
    )


def forbidden(request, exception):
    return error(
        403,
        "Akses terbatas",
        "Akun Anda tidak memiliki izin untuk membuka halaman atau melakukan tindakan ini.",
    )


def csrf(request, reason=""):
    if settings.PREVIEW:
        # Record a diagnostic category only, never request data, session identifiers or tokens.
        category = "token"
        if reason == REASON_NO_CSRF_COOKIE:
            category = "session"
        elif reason.startswith("Origin checking"):
            category = "origin"
        elif reason.startswith("Referer checking"):
            category = "referer"
        logging.getLogger(__name__).warning("Live Preview: CSRF rejected (%s)", category)
        return error(
            403,
            "Sesi pratinjau tidak dapat diverifikasi",
            "Muat ulang halaman masuk untuk memulai sesi demo baru di panel ini.",
            preview_login=True,
        )
    return error(
        403,
        "Sesi perlu diperbarui",
        "Buka kembali halaman, pastikan cookie diizinkan, lalu kirim ulang formulir.",
    )


def not_found(request, exception):
    return error(
        404,
        "Halaman tidak ditemukan",
        "Halaman atau data yang Anda cari tidak tersedia untuk akun atau periode ini.",
    )


def internal(request):
    return error(
        500,
        "Terjadi gangguan",
        "Coba beberapa saat lagi. Jika masih terjadi, hubungi administrator sekolah.",
    )
