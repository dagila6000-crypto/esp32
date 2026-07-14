from rest_framework.permissions import BasePermission, SAFE_METHODS

from ..models import User


class IsAdmin(BasePermission):
    """Full access. Can view and modify everything."""

    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role == User.Role.ADMIN


class IsManager(BasePermission):
    """Pool manager access."""

    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role == User.Role.MANAGER


class IsOperator(BasePermission):
    """Operator access."""

    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role == User.Role.OPERATOR


class IsContractor(BasePermission):
    """Contractor access."""

    def has_permission(self, request, view):
        return (
            request.user.is_authenticated and request.user.role == User.Role.CONTRACTOR
        )


class IsStaff(BasePermission):
    """Contract & billing staff access."""

    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role == User.Role.STAFF


class IsBeneficiary(BasePermission):
    """Beneficiary (read-only limited) access."""

    def has_permission(self, request, view):
        return (
            request.user.is_authenticated
            and request.user.role == User.Role.BENEFICIARY
        )


class IsAdminOrManager(BasePermission):
    """Admin or Manager access."""

    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False
        return request.user.role in (User.Role.ADMIN, User.Role.MANAGER)


class IsAdminOrReadOnly(BasePermission):
    """Admin can modify; all authenticated users can read."""

    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False
        if request.method in SAFE_METHODS:
            return True
        return request.user.role == User.Role.ADMIN


class IsAdminOrStaff(BasePermission):
    """Admin or Staff can access."""

    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False
        return request.user.role in (User.Role.ADMIN, User.Role.STAFF)


class IsAdminManagerOrOperator(BasePermission):
    """Admin, Manager, or Operator access."""

    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False
        return request.user.role in (
            User.Role.ADMIN,
            User.Role.MANAGER,
            User.Role.OPERATOR,
        )


class IsAlertAssigneeOrAdmin(BasePermission):
    """Only the assigned operator, their pool manager, or admin can act on an alert."""

    def has_object_permission(self, request, view, obj):
        if request.user.role == User.Role.ADMIN:
            return True
        if request.user.role == User.Role.MANAGER:
            # Manager can act on alerts in their pool
            return obj.assigned_pool and obj.assigned_pool.manager == request.user
        if request.user.role == User.Role.OPERATOR:
            # Assigned to this operator
            if obj.assigned_operator == request.user:
                return True
            # Unassigned alert in the operator's pool — can claim it
            if obj.assigned_operator is None and obj.assigned_pool is not None:
                return obj.assigned_pool.operators.filter(id=request.user.id).exists()
            return False
        return False
