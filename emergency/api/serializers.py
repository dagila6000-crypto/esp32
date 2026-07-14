from rest_framework import serializers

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


# ──────────────────────────────────────────────
#  USER
# ──────────────────────────────────────────────


class UserSerializer(serializers.ModelSerializer):
    role_display = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "email",
            "first_name",
            "last_name",
            "role",
            "role_display",
            "phone",
            "is_active",
        ]
        read_only_fields = ["id"]

    def get_role_display(self, obj):
        return obj.get_role_display()


# ──────────────────────────────────────────────
#  OPERATOR POOL
# ──────────────────────────────────────────────


class OperatorPoolSerializer(serializers.ModelSerializer):
    operator_count = serializers.SerializerMethodField()

    class Meta:
        model = OperatorPool
        fields = [
            "id",
            "name",
            "manager",
            "manager_id",
            "operators",
            "operator_count",
            "timezone",
            "max_concurrent_alerts",
            "is_active",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]

    def get_operator_count(self, obj):
        return obj.operators.count()


# ──────────────────────────────────────────────
#  CUSTOMER (BENEFICIARY)
# ──────────────────────────────────────────────


class CustomerRelativeSerializer(serializers.ModelSerializer):
    class Meta:
        model = CustomerRelative
        fields = "__all__"


class CustomerNeighborSerializer(serializers.ModelSerializer):
    class Meta:
        model = CustomerNeighbor
        fields = "__all__"


class CustomerSerializer(serializers.ModelSerializer):
    relatives = CustomerRelativeSerializer(many=True, read_only=True)
    neighbors = CustomerNeighborSerializer(many=True, read_only=True)

    class Meta:
        model = Customer
        fields = [
            "id",
            "user",
            "contractor",
            "full_name",
            "phone_primary",
            "phone_secondary",
            "address",
            "latitude",
            "longitude",
            "emergency_medical_notes",
            "language_preference",
            "is_active",
            "relatives",
            "neighbors",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


# ──────────────────────────────────────────────
#  CONTRACT
# ──────────────────────────────────────────────


class ContractSerializer(serializers.ModelSerializer):
    is_suspended = serializers.BooleanField(read_only=True)

    class Meta:
        model = Contract
        fields = [
            "id",
            "contractor",
            "beneficiary",
            "service_level",
            "start_date",
            "end_date",
            "monthly_fee",
            "payment_status",
            "is_active",
            "is_suspended",
            "preferred_pool",
            "escalation_plan",
            "grace_period_days",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


# ──────────────────────────────────────────────
#  PROBE DEVICE
# ──────────────────────────────────────────────


class ProbeDeviceSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProbeDevice
        fields = [
            "id",
            "device_id",
            "device_type",
            "customer",
            "firmware",
            "battery_level",
            "signal_strength",
            "last_heartbeat",
            "is_online",
            "latitude",
            "longitude",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "auth_token", "created_at", "updated_at"]


# ──────────────────────────────────────────────
#  ALERT
# ──────────────────────────────────────────────


class AlertHistorySerializer(serializers.ModelSerializer):
    changed_by_name = serializers.SerializerMethodField()

    class Meta:
        model = AlertHistory
        fields = [
            "id",
            "alert",
            "changed_by",
            "changed_by_name",
            "from_status",
            "to_status",
            "changed_at",
            "notes",
        ]
        read_only_fields = "__all__"

    def get_changed_by_name(self, obj):
        if obj.changed_by:
            return str(obj.changed_by)
        return "System"


class AlertListSerializer(serializers.ModelSerializer):
    customer_name = serializers.SerializerMethodField()
    pool_name = serializers.SerializerMethodField()
    operator_name = serializers.SerializerMethodField()

    class Meta:
        model = Alert
        fields = [
            "id",
            "status",
            "severity",
            "customer",
            "customer_name",
            "assigned_pool",
            "pool_name",
            "assigned_operator",
            "operator_name",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def get_customer_name(self, obj):
        return obj.customer.full_name if obj.customer else ""

    def get_pool_name(self, obj):
        return obj.assigned_pool.name if obj.assigned_pool else ""

    def get_operator_name(self, obj):
        return str(obj.assigned_operator) if obj.assigned_operator else "Unassigned"


class AlertDetailSerializer(serializers.ModelSerializer):
    history = AlertHistorySerializer(many=True, read_only=True)
    customer_name = serializers.SerializerMethodField()

    class Meta:
        model = Alert
        fields = [
            "id",
            "status",
            "severity",
            "probe_device",
            "customer",
            "customer_name",
            "contract",
            "assigned_pool",
            "assigned_operator",
            "location",
            "latitude",
            "longitude",
            "callback_started_at",
            "resolved_at",
            "closed_at",
            "escalation_step",
            "escalation_plan_snapshot",
            "intervention_notes",
            "resolution_notes",
            "created_at",
            "updated_at",
            "history",
        ]
        read_only_fields = [
            "id",
            "created_at",
            "updated_at",
            "resolved_at",
            "closed_at",
        ]

    def get_customer_name(self, obj):
        return obj.customer.full_name if obj.customer else ""


# ──────────────────────────────────────────────
#  INVOICE & PAYMENT
# ──────────────────────────────────────────────


class PaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = "__all__"
        read_only_fields = ["id", "paid_at"]


class InvoiceSerializer(serializers.ModelSerializer):
    payments = PaymentSerializer(many=True, read_only=True)
    total_paid = serializers.SerializerMethodField()
    balance_due = serializers.SerializerMethodField()

    class Meta:
        model = Invoice
        fields = [
            "id",
            "contract",
            "period_start",
            "period_end",
            "amount",
            "status",
            "payments",
            "total_paid",
            "balance_due",
            "created_at",
            "sent_at",
        ]
        read_only_fields = ["id", "created_at"]

    def get_total_paid(self, obj):
        return sum(p.amount for p in obj.payments.all())

    def get_balance_due(self, obj):
        return obj.amount - self.get_total_paid(obj)


# ──────────────────────────────────────────────
#  ESCALATION & WORKFLOW ACTIONS
# ──────────────────────────────────────────────


class AlertActionSerializer(serializers.Serializer):
    """Used for alert workflow action requests."""

    ACTION_CHOICES = [
        "start_callback",
        "mark_false_alert",
        "mark_no_assistance",
        "mark_assistance_needed",
        "mark_no_reply",
        "escalate",
        "resolve",
        "close",
        "manager_take_over",
    ]

    action = serializers.ChoiceField(choices=ACTION_CHOICES)
    severity = serializers.ChoiceField(
        choices=["LOW", "MEDIUM", "HIGH", "VITAL"],
        required=False,
        allow_null=True,
    )
    notes = serializers.CharField(required=False, default="", allow_blank=True)

    def validate(self, data):
        """Require severity when action is mark_assistance_needed."""
        if data.get("action") == "mark_assistance_needed" and not data.get("severity"):
            raise serializers.ValidationError(
                {"severity": "Severity is required when action is 'mark_assistance_needed'."}
            )
        return data


# ──────────────────────────────────────────────
#  SUPPORTING MODELS
# ──────────────────────────────────────────────


class NearAmbulanceSerializer(serializers.ModelSerializer):
    class Meta:
        model = NearAmbulance
        fields = "__all__"


class NearHospitalSerializer(serializers.ModelSerializer):
    class Meta:
        model = NearHospital
        fields = "__all__"


class MonitoringScheduleSerializer(serializers.ModelSerializer):
    class Meta:
        model = MonitoringSchedule
        fields = "__all__"
