from functools import wraps

from django.contrib.auth.backends import ModelBackend
from django.core.exceptions import PermissionDenied
from django.db.models.functions import Lower

from .models import User


class SchoolBackend(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        if not username or not password:
            return None
        field = "email" if "@" in username else "username"
        try:
            user = (
                User.objects.select_related("teacher")
                .alias(identity=Lower(field))
                .get(identity=username.strip().lower())
            )
        except User.DoesNotExist:
            User().set_password(password)  # Same password hashing cost even for unknown identities.
            return None
        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None

    def user_can_authenticate(self, user):
        return user.is_active and (not user.is_teacher or user.teacher.active)

    def get_user(self, user_id):
        user = User.objects.select_related("student", "teacher").filter(pk=user_id).first()
        return user if user and self.user_can_authenticate(user) else None


def roles_required(*allowed):
    """LoginRequiredMiddleware enforces login by default. Role checks also apply to POSTs."""

    def decorate(view):
        @wraps(view)
        def guarded(request, *args, **kwargs):
            if request.user.role not in allowed:
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return guarded

    return decorate


admin_required = roles_required(User.Role.ADMIN)
teaching_required = roles_required(User.Role.ADMIN, User.Role.TEACHER)
