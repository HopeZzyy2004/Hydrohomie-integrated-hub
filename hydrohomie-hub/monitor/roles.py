from django.contrib.auth.mixins import AccessMixin
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied
from rest_framework.permissions import SAFE_METHODS, BasePermission

VIEWER, OPERATOR, ADMIN = "Viewer", "Operator", "Admin"
LEVEL = {VIEWER: 1, OPERATOR: 2, ADMIN: 3}


def role_of(user):
    if not user.is_authenticated:
        return None
    if user.is_superuser or user.is_staff:
        return ADMIN
    names = set(user.groups.values_list("name", flat=True))
    for role in (ADMIN, OPERATOR, VIEWER):
        if role in names:
            return role
    return None # transitional: accounts without a group keep today's access


def set_role(user, role):
    if role not in LEVEL:
        raise ValueError(f"Unknown role: {role}")
    groups = {name: Group.objects.get_or_create(name=name)[0] for name in LEVEL}
    user.groups.remove(*groups.values())
    user.groups.add(groups[role])
    user.is_staff = role == ADMIN
    user.save(update_fields=["is_staff"])


class RoleRequiredMixin(AccessMixin):
    min_role = OPERATOR

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if LEVEL.get(role_of(request.user), 0) < LEVEL[self.min_role]:
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)


class ViewerRequiredMixin(RoleRequiredMixin):
    min_role = VIEWER


class OperatorRequiredMixin(RoleRequiredMixin):
    min_role = OPERATOR


class AdminRequiredMixin(RoleRequiredMixin):
    min_role = ADMIN


def role_context(request):
    level = LEVEL.get(role_of(request.user), 0)
    return {"role": role_of(request.user),
            "is_operator": level >= LEVEL[OPERATOR],
            "is_admin": level >= LEVEL[ADMIN]}
    
ROLE_CHOICES = [(VIEWER, "Viewer"), (OPERATOR, "Operator"), (ADMIN, "Admin")]


class RoleAllowed(BasePermission):
    """Viewers may read the API. Writing needs Operator or Admin."""

    def has_permission(self, request, view):
        role = role_of(request.user)
        if role is None:
            return False
        needed = VIEWER if request.method in SAFE_METHODS else OPERATOR
        return LEVEL[role] >= LEVEL[needed]