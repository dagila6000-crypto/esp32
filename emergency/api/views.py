from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from ..models import (
    Alert,
    AlertHistory,
    Contract,
    Customer,
    CustomerNeighbor,
    CustomerRelative,
    Invoice,
    MonitoringSchedule,
    NearAmbulance,
    NearHospital,
    OperatorPool,
    Payment,
    ProbeDevice,
    User,
)
from .permissions import (
    IsAdmin,
    IsAdminManagerOrOperator,
    IsAdminOrManager,
    IsAdminOrReadOnly,
    IsAdminOrStaff,
    IsAlertAssigneeOrAdmin,
)
from .serializers import (
    AlertActionSerializer,
    AlertDetailSerializer,
    AlertListSerializer,
    ContractSerializer,
    CustomerSerializer,
    InvoiceSerializer,
    MonitoringScheduleSerializer,
    NearAmbulanceSerializer,
    NearHospitalSerializer,
    OperatorPoolSerializer,
    PaymentSerializer,
    ProbeDeviceSerializer,
    UserSerializer,
)


# ──────────────────────────────────────────────
#  USER VIEWSET
# ──────────────────────────────────────────────


class UserViewSet(viewsets.ModelViewSet):
    """Manage system users. Admin only for writes, read-only for others."""

    queryset = User.objects.all()
    serializer_class = UserSerializer
    permission_classes = [IsAdminOrReadOnly]

    def get_queryset(self):
        qs = super().get_queryset()
        role = self.request.query_params.get("role")
        if role:
            qs = qs.filter(role=role)
        return qs


# ──────────────────────────────────────────────
#  OPERATOR POOL VIEWSET
# ──────────────────────────────────────────────


class OperatorPoolViewSet(viewsets.ModelViewSet):
    """Manage operator pools."""

    queryset = OperatorPool.objects.all()
    serializer_class = OperatorPoolSerializer
    permission_classes = [IsAdminOrManager]

    def get_queryset(self):
        user = self.request.user
        if user.role == User.Role.ADMIN:
            return OperatorPool.objects.all()
        # Managers can only see their own pools
        return OperatorPool.objects.filter(manager=user)


# ──────────────────────────────────────────────
#  CUSTOMER VIEWSET
# ──────────────────────────────────────────────


class CustomerViewSet(viewsets.ModelViewSet):
    """Manage beneficiaries. Admin/Staff can modify; others read-only."""

    queryset = Customer.objects.all()
    serializer_class = CustomerSerializer
    permission_classes = [IsAdminOrStaff]

    def get_queryset(self):
        user = self.request.user
        if user.role == User.Role.ADMIN:
            return Customer.objects.all()
        if user.role == User.Role.STAFF:
            return Customer.objects.all()
        if user.role == User.Role.CONTRACTOR:
            return Customer.objects.filter(contractor=user)
        if user.role == User.Role.MANAGER:
            # Managers see beneficiaries in their pool(s)
            pool_ids = OperatorPool.objects.filter(
                manager=user
            ).values_list("id", flat=True)
            contract_ids = Contract.objects.filter(
                preferred_pool__in=pool_ids
            ).values_list("beneficiary_id", flat=True)
            return Customer.objects.filter(id__in=contract_ids)
        if user.role == User.Role.OPERATOR:
            # Operators see beneficiaries for alerts they handle
            alert_customer_ids = Alert.objects.filter(
                assigned_operator=user
            ).values_list("customer_id", flat=True)
            return Customer.objects.filter(id__in=alert_customer_ids)
        if user.role == User.Role.BENEFICIARY:
            return Customer.objects.filter(user=user)
        return Customer.objects.none()


# ──────────────────────────────────────────────
#  CONTRACT VIEWSET
# ──────────────────────────────────────────────


class ContractViewSet(viewsets.ModelViewSet):
    """Manage contracts. Admin/Staff can modify; others read-only."""

    queryset = Contract.objects.all()
    serializer_class = ContractSerializer
    permission_classes = [IsAdminOrStaff]

    def get_queryset(self):
        user = self.request.user
        if user.role in (User.Role.ADMIN, User.Role.STAFF):
            return Contract.objects.all()
        if user.role == User.Role.CONTRACTOR:
            return Contract.objects.filter(contractor=user)
        return Contract.objects.none()


# ──────────────────────────────────────────────
#  PROBE DEVICE VIEWSET
# ──────────────────────────────────────────────


class ProbeDeviceViewSet(viewsets.ModelViewSet):
    """Manage IoT probe devices."""

    queryset = ProbeDevice.objects.all()
    serializer_class = ProbeDeviceSerializer
    permission_classes = [IsAdminOrManager]

    def get_queryset(self):
        user = self.request.user
        if user.role == User.Role.ADMIN:
            return ProbeDevice.objects.all()
        return ProbeDevice.objects.filter(customer__contractor=user)

    @action(detail=True, methods=["post"])
    def heartbeat(self, request, pk=None):
        """Record a heartbeat from a probe device."""
        device = self.get_object()
        device.last_heartbeat = timezone.now()
        device.is_online = True
        device.battery_level = request.data.get(
            "battery_level", device.battery_level
        )
        device.signal_strength = request.data.get(
            "signal_strength", device.signal_strength
        )
        device.save()
        return Response({"status": "ok"})


# ──────────────────────────────────────────────
#  ALERT VIEWSET
# ──────────────────────────────────────────────


class AlertViewSet(viewsets.ModelViewSet):
    """Manage alerts. Supports workflow actions via POST /{id}/action/."""

    queryset = Alert.objects.all()
    permission_classes = [IsAdminManagerOrOperator]

    def get_permissions(self):
        """
        Apply object-level permissions for the action endpoint.
        """
        perms = super().get_permissions()
        if self.action == "action":
            perms.append(IsAlertAssigneeOrAdmin())
        return perms

    def get_serializer_class(self):
        if self.action == "list":
            return AlertListSerializer
        return AlertDetailSerializer

    def get_queryset(self):
        user = self.request.user
        if user.role == User.Role.ADMIN:
            return Alert.objects.all()
        if user.role == User.Role.MANAGER:
            pool_ids = OperatorPool.objects.filter(
                manager=user
            ).values_list("id", flat=True)
            return Alert.objects.filter(assigned_pool__in=pool_ids)
        if user.role == User.Role.OPERATOR:
            return Alert.objects.filter(
                assigned_operator=user
            ) | Alert.objects.filter(
                assigned_pool__operators=user, assigned_operator__isnull=True
            ).distinct()
        return Alert.objects.none()

    @action(detail=True, methods=["post"])
    def action(self, request, pk=None):
        """
        Perform a workflow action on an alert.
        Body: { "action": "...", "severity": "...", "notes": "..." }
        """
        alert = self.get_object()
        serializer = AlertActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        action_name = serializer.validated_data["action"]
        severity = serializer.validated_data.get("severity")
        notes = serializer.validated_data.get("notes", "")

        action_map = {
            "start_callback": lambda: alert.start_callback(
                request.user, notes=notes
            ),
            "mark_false_alert": lambda: alert.mark_false_alert(
                request.user, notes=notes
            ),
            "mark_no_assistance": lambda: alert.mark_no_assistance(
                request.user, notes=notes
            ),
            "mark_assistance_needed": lambda: alert.mark_assistance_needed(
                request.user, severity=severity, notes=notes
            ),
            "mark_no_reply": lambda: alert.mark_no_reply(
                request.user, notes=notes
            ),
            "escalate": lambda: alert.escalate(
                request.user, notes=notes
            ),
            "resolve": lambda: alert.resolve(
                request.user, notes=notes
            ),
            "close": lambda: alert.close(
                request.user, notes=notes
            ),
            "manager_take_over": lambda: alert.manager_take_over(
                request.user, notes=notes
            ),
        }

        handler = action_map.get(action_name)
        if handler is None:
            return Response(
                {"error": f"Unknown action: {action_name}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            handler()
            return Response(AlertDetailSerializer(alert).data)
        except ValueError as e:
            return Response(
                {"error": str(e)}, status=status.HTTP_400_BAD_REQUEST
            )


# ──────────────────────────────────────────────
#  INVOICE & PAYMENT VIEWSETS
# ──────────────────────────────────────────────


class InvoiceViewSet(viewsets.ModelViewSet):
    """Manage invoices. Admin/Staff only."""

    queryset = Invoice.objects.all()
    serializer_class = InvoiceSerializer
    permission_classes = [IsAdminOrStaff]


class PaymentViewSet(viewsets.ModelViewSet):
    """Manage payments. Admin/Staff only."""

    queryset = Payment.objects.all()
    serializer_class = PaymentSerializer
    permission_classes = [IsAdminOrStaff]


# ──────────────────────────────────────────────
#  SUPPORTING MODELS VIEWSETS
# ──────────────────────────────────────────────


class NearAmbulanceViewSet(viewsets.ModelViewSet):
    """Manage ambulance services."""

    queryset = NearAmbulance.objects.all()
    serializer_class = NearAmbulanceSerializer
    permission_classes = [IsAdminOrManager]


class NearHospitalViewSet(viewsets.ModelViewSet):
    """Manage hospitals."""

    queryset = NearHospital.objects.all()
    serializer_class = NearHospitalSerializer
    permission_classes = [IsAdminOrManager]


class MonitoringScheduleViewSet(viewsets.ModelViewSet):
    """Manage monitoring schedules."""

    queryset = MonitoringSchedule.objects.all()
    serializer_class = MonitoringScheduleSerializer
    permission_classes = [IsAdminOrStaff]
