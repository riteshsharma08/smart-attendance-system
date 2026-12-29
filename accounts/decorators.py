from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

from accounts.models import User


def role_required(*allowed_roles: str):
    """Ensure the authenticated active user holds one of the permitted roles."""

    def decorator(view_func):
        @login_required
        @wraps(view_func)
        def _wrapped_view(request, *args, **kwargs):
            user = request.user
            if not user.is_active:
                raise PermissionDenied("Your account is inactive.")
            if user.is_superuser and User.Role.ADMIN in allowed_roles:
                return view_func(request, *args, **kwargs)
            if user.role not in allowed_roles:
                raise PermissionDenied("You do not have permission to access this resource.")
            return view_func(request, *args, **kwargs)

        return _wrapped_view

    return decorator


admin_required = role_required(User.Role.ADMIN)
faculty_required = role_required(User.Role.FACULTY)
student_required = role_required(User.Role.STUDENT)
faculty_or_admin_required = role_required(User.Role.FACULTY, User.Role.ADMIN)
