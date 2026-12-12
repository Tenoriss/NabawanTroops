from hashlib import sha256

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_not_required
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods, require_POST

from academy import access
from academy.models import record_activity

from .auth import SchoolBackend
from .forms import ChangePasswordForm, ProfileForm, SignInForm
from .models import User


def local_redirect(request):
    path = request.POST.get("next", "")
    if path.startswith("/") and url_has_allowed_host_and_scheme(
        path, allowed_hosts=set(), require_https=request.is_secure()
    ):
        return redirect(path)
    return redirect("dashboard")


@login_not_required
@sensitive_post_parameters("password")
@require_http_methods(["GET", "POST"])
def sign_in(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    form = SignInForm(request, request.POST if request.method == "POST" else None)
    if request.method == "POST":
        identity = request.POST.get("username", "").strip().lower()
        key = "login:" + sha256(identity.encode()).hexdigest()
        if cache.get(key, 0) >= 6:
            form = SignInForm(request)
            messages.error(request, "Terlalu banyak percobaan. Silakan coba lagi dalam 5 menit.")
        elif form.is_valid():
            cache.delete(key)
            login(request, form.user)
            if form.cleaned_data["remember"]:
                request.session.set_expiry(7 * 86400)
            return local_redirect(request)
        elif not cache.add(key, 1, timeout=300):
            try:
                cache.incr(key)
            except ValueError:  # Entry expired between add() and incr().
                cache.add(key, 1, timeout=300)
    return render(
        request,
        "accounts/login.html",
        {
            "form": form,
            "demo": settings.DEMO,
            "preview": settings.PREVIEW,
            "next": request.POST.get("next", request.GET.get("next", "")),
        },
    )


@login_not_required
@require_POST
def demo_sign_in(request):
    if not settings.DEMO:
        raise Http404
    if request.user.is_authenticated:
        return redirect("dashboard")
    user = User.objects.filter(role=request.POST.get("role"), demo_access=True).first()
    if user and SchoolBackend().user_can_authenticate(user):
        login(request, user, backend="accounts.auth.SchoolBackend")
        return redirect("dashboard")
    messages.error(request, "Akun demonstrasi belum tersedia. Jalankan seed_demo terlebih dahulu.")
    return redirect("login")


@require_POST
def sign_out(request):
    logout(request)
    return redirect("login")


@require_POST
def switch_period(request):
    try:
        pk = int(request.POST.get("period", ""))
    except ValueError as exc:
        raise Http404 from exc
    period = get_object_or_404(access.periods(request.user), pk=pk)
    request.session["period_id"] = period.pk
    return local_redirect(request)


@sensitive_post_parameters()
@require_http_methods(["GET", "POST"])
def profile(request):
    user = request.user
    action = request.POST.get("action")
    details = (
        ProfileForm(request.POST if action == "details" else None, instance=user)
        if user.is_admin
        else None
    )
    password = ChangePasswordForm(user, request.POST if action == "password" else None)
    if request.method == "POST":
        if action == "details" and not user.is_admin:
            raise PermissionDenied
        if action == "details" and details.is_valid():
            try:
                with transaction.atomic():
                    details.save()
                    record_activity(user, "Profil administrator diperbarui", user)
            except IntegrityError:
                details.add_error(None, "Email tidak tersedia.")
            else:
                messages.success(request, "Profil berhasil diperbarui.")
                return redirect("profile")
        if action == "password" and password.is_valid():
            with transaction.atomic():
                password.save()
                record_activity(user, "Kata sandi diperbarui", user)
            update_session_auth_hash(request, user)
            messages.success(request, "Kata sandi telah diubah.")
            return redirect("profile")
    period = access.current_period(request)
    member = access.enrollments(user, period).first() if user.is_student else None
    return render(
        request,
        "accounts/profile.html",
        {
            "title": "Profil saya",
            "details": details,
            "password_form": password,
            "member": member,
            "section": "profile",
        },
    )
