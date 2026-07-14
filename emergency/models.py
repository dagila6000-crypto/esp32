import uuid

from django.contrib.auth.models import AbstractUser
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone


# Avoid circular imports by lazy-importing AlertHistory in methods below.


# ──────────────────────────────────────────────
#  USER
# ──────────────────────────────────────────────


class User(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = "ADMIN", "System Administrator"
        MANAGER = "MANAGER", "Pool Manager"
        OPERATOR = "OPERATOR", "Operator"
        CONTRACTOR = "CONTRACTOR", "Contractor"
        BENEFICIARY = "BENEFICIARY", "Beneficiary"
        STAFF = "STAFF", "Contract & Billing Staff"

    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.OPERATOR,
        verbose_name="User Role",
        help_text="System role determining permissions and access.",
    )
    phone = models.CharField(
        max_length=20, blank=True, default="", verbose_name="Phone Number"
    )

    class Meta:
        verbose_name = "User"
        verbose_name_plural = "Users"

    def __str__(self):
        return f"{self.get_full_name() or self.username} ({self.get_role_display()})"


# ──────────────────────────────────────────────
#  OPERATOR POOL
# ──────────────────────────────────────────────


class OperatorPool(models.Model):
    name = models.CharField(max_length=100, unique=True, verbose_name="Pool Name")
    manager = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="managed_pools",
        limit_choices_to={"role": User.Role.MANAGER},
        verbose_name="Pool Manager",
    )
    operators = models.ManyToManyField(
        User,
        blank=True,
        related_name="operator_pools",
        limit_choices_to={"role": User.Role.OPERATOR},
        verbose_name="Operators",
    )
    timezone = models.CharField(
        max_length=50, default="Asia/Ho_Chi_Minh", verbose_name="Timezone"
    )
    max_concurrent_alerts = models.PositiveIntegerField(
        default=10, verbose_name="Max Concurrent Alerts"
    )
    is_active = models.BooleanField(default=True, verbose_name="Active")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Operator Pool"
        verbose_name_plural = "Operator Pools"

    def __str__(self):
        return self.name


# ──────────────────────────────────────────────
#  CUSTOMER (BENEFICIARY)
# ──────────────────────────────────────────────


class Customer(models.Model):
    """The monitored individual (beneficiary)."""

    user = models.OneToOneField(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="beneficiary_profile",
        verbose_name="User Account (optional)",
        help_text="Linked User account if beneficiary has login access.",
    )
    contractor = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="beneficiaries",
        limit_choices_to={"role": User.Role.CONTRACTOR},
        verbose_name="Contractor",
        help_text="The contractor who pays for the service.",
    )
    full_name = models.CharField(max_length=200, verbose_name="Full Name")
    phone_primary = models.CharField(max_length=20, verbose_name="Primary Phone")
    phone_secondary = models.CharField(
        max_length=20, blank=True, default="", verbose_name="Secondary Phone"
    )
    address = models.TextField(verbose_name="Address")
    latitude = models.FloatField(null=True, blank=True, verbose_name="Latitude")
    longitude = models.FloatField(null=True, blank=True, verbose_name="Longitude")
    emergency_medical_notes = models.TextField(
        blank=True, default="", verbose_name="Emergency Medical Notes"
    )
    language_preference = models.CharField(
        max_length=50, default="vi", verbose_name="Language Preference"
    )
    is_active = models.BooleanField(default=True, verbose_name="Active")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Customer (Beneficiary)"
        verbose_name_plural = "Customers (Beneficiaries)"

    def __str__(self):
        return f"{self.full_name}"


# ──────────────────────────────────────────────
#  CONTRACT
# ──────────────────────────────────────────────


class Contract(models.Model):
    class ServiceLevel(models.TextChoices):
        MONITORING_24H = "MONITORING_24H", "24/7 Monitoring"
        BASIC = "BASIC", "Basic"
        PREMIUM = "PREMIUM", "Premium"
        CUSTOM = "CUSTOM", "Custom"

    class PaymentStatus(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        OVERDUE = "OVERDUE", "Overdue"
        SUSPENDED = "SUSPENDED", "Suspended"

    contractor = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="contracts_as_contractor",
        limit_choices_to={"role": User.Role.CONTRACTOR},
        verbose_name="Contractor",
    )
    beneficiary = models.ForeignKey(
        Customer,
        on_delete=models.CASCADE,
        related_name="contracts",
        verbose_name="Beneficiary",
    )
    service_level = models.CharField(
        max_length=20,
        choices=ServiceLevel.choices,
        default=ServiceLevel.MONITORING_24H,
        verbose_name="Service Level",
    )
    start_date = models.DateField(verbose_name="Start Date")
    end_date = models.DateField(null=True, blank=True, verbose_name="End Date")
    monthly_fee = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0)],
        verbose_name="Monthly Fee",
    )
    payment_status = models.CharField(
        max_length=20,
        choices=PaymentStatus.choices,
        default=PaymentStatus.ACTIVE,
        verbose_name="Payment Status",
    )
    is_active = models.BooleanField(default=True, verbose_name="Active")
    preferred_pool = models.ForeignKey(
        OperatorPool,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="preferred_contracts",
        verbose_name="Preferred Pool",
    )
    escalation_plan = models.JSONField(
        default=list,
        blank=True,
        verbose_name="Escalation Plan",
        help_text="Ordered list of escalation steps as JSON.",
    )
    grace_period_days = models.PositiveIntegerField(
        default=7, verbose_name="Grace Period (days)"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Contract"
        verbose_name_plural = "Contracts"

    def __str__(self):
        return f"Contract {self.id} — {self.beneficiary.full_name} ({self.service_level})"

    @property
    def is_suspended(self):
        """Check if contract is suspended due to non-payment."""
        return (
            self.payment_status == self.PaymentStatus.SUSPENDED
            or not self.is_active
        )


# ──────────────────────────────────────────────
#  CUSTOMER RELATIVE
# ──────────────────────────────────────────────


class CustomerRelative(models.Model):
    customer = models.ForeignKey(
        Customer, on_delete=models.CASCADE, related_name="relatives"
    )
    name = models.CharField(max_length=200, verbose_name="Name")
    phone = models.CharField(max_length=20, verbose_name="Phone")
    relationship = models.CharField(
        max_length=100, blank=True, default="", verbose_name="Relationship"
    )
    priority = models.PositiveIntegerField(
        default=0, verbose_name="Priority (lower = higher)"
    )
    has_key = models.BooleanField(default=False, verbose_name="Has Key to Property")

    class Meta:
        verbose_name = "Customer Relative"
        verbose_name_plural = "Customer Relatives"
        ordering = ["priority"]

    def __str__(self):
        return f"{self.name} ({self.relationship}) — {self.customer.full_name}"


# ──────────────────────────────────────────────
#  CUSTOMER NEIGHBOR
# ──────────────────────────────────────────────


class CustomerNeighbor(models.Model):
    customer = models.ForeignKey(
        Customer, on_delete=models.CASCADE, related_name="neighbors"
    )
    name = models.CharField(max_length=200, verbose_name="Name")
    phone = models.CharField(max_length=20, verbose_name="Phone")
    priority = models.PositiveIntegerField(
        default=0, verbose_name="Priority (lower = higher)"
    )
    has_key = models.BooleanField(default=False, verbose_name="Has Key to Property")

    class Meta:
        verbose_name = "Customer Neighbor"
        verbose_name_plural = "Customer Neighbors"
        ordering = ["priority"]

    def __str__(self):
        return f"{self.name} — {self.customer.full_name}"


# ──────────────────────────────────────────────
#  NEAR AMBULANCE
# ──────────────────────────────────────────────


class NearAmbulance(models.Model):
    name = models.CharField(max_length=200, verbose_name="Service Name")
    phone = models.CharField(max_length=20, verbose_name="Phone")
    latitude = models.FloatField(verbose_name="Latitude")
    longitude = models.FloatField(verbose_name="Longitude")
    service_radius_km = models.FloatField(
        default=10.0, verbose_name="Service Radius (km)"
    )
    is_24h = models.BooleanField(default=True, verbose_name="24-Hour Availability")

    class Meta:
        verbose_name = "Near Ambulance"
        verbose_name_plural = "Near Ambulances"

    def __str__(self):
        return self.name


# ──────────────────────────────────────────────
#  NEAR HOSPITAL
# ──────────────────────────────────────────────


class NearHospital(models.Model):
    name = models.CharField(max_length=200, verbose_name="Hospital Name")
    phone = models.CharField(max_length=20, blank=True, default="", verbose_name="Phone")
    latitude = models.FloatField(verbose_name="Latitude")
    longitude = models.FloatField(verbose_name="Longitude")
    service_radius_km = models.FloatField(
        default=10.0, verbose_name="Service Radius (km)"
    )
    has_trauma_unit = models.BooleanField(default=False, verbose_name="Trauma Unit")
    has_cardiac_unit = models.BooleanField(default=False, verbose_name="Cardiac Unit")

    class Meta:
        verbose_name = "Near Hospital"
        verbose_name_plural = "Near Hospitals"

    def __str__(self):
        return self.name


# ──────────────────────────────────────────────
#  PROBE DEVICE (IoT)
# ──────────────────────────────────────────────


class ProbeDevice(models.Model):
    class DeviceType(models.TextChoices):
        SOS_BUTTON = "SOS_BUTTON", "SOS Button"
        AUDIO_MONITOR = "AUDIO_MONITOR", "Audio Monitor"
        FALL_SENSOR = "FALL_SENSOR", "Fall Sensor"
        VITAL_SIGN_MONITOR = "VITAL_SIGN_MONITOR", "Vital Sign Monitor"

    device_id = models.CharField(
        max_length=100, unique=True, verbose_name="Device ID"
    )
    device_type = models.CharField(
        max_length=30, choices=DeviceType.choices, verbose_name="Device Type"
    )
    customer = models.ForeignKey(
        Customer,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="probe_devices",
        verbose_name="Assigned Beneficiary",
    )
    firmware = models.CharField(
        max_length=50, blank=True, default="", verbose_name="Firmware Version"
    )
    battery_level = models.PositiveIntegerField(
        null=True, blank=True, verbose_name="Battery Level (%)"
    )
    signal_strength = models.IntegerField(
        null=True, blank=True, verbose_name="Signal Strength (dBm)"
    )
    last_heartbeat = models.DateTimeField(
        null=True, blank=True, verbose_name="Last Heartbeat"
    )
    is_online = models.BooleanField(default=False, verbose_name="Online")
    latitude = models.FloatField(null=True, blank=True, verbose_name="Latitude")
    longitude = models.FloatField(null=True, blank=True, verbose_name="Longitude")
    auth_token = models.CharField(
        max_length=255, unique=True, verbose_name="Auth Token"
    )
    is_active = models.BooleanField(default=True, verbose_name="Active")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Probe Device"
        verbose_name_plural = "Probe Devices"

    def __str__(self):
        return f"{self.get_device_type_display()} — {self.device_id}"


# ──────────────────────────────────────────────
#  MONITORING SCHEDULE
# ──────────────────────────────────────────────


class MonitoringSchedule(models.Model):
    customer = models.ForeignKey(
        Customer, on_delete=models.CASCADE, related_name="monitoring_schedules"
    )
    time = models.TimeField(verbose_name="Check-in Time")
    days_of_week = models.CharField(
        max_length=20,
        verbose_name="Days of Week",
        help_text="Comma-separated: MON,TUE,WED,THU,FRI,SAT,SUN",
    )
    next_scheduled_check = models.DateTimeField(
        null=True, blank=True, verbose_name="Next Scheduled Check"
    )
    is_active = models.BooleanField(default=True, verbose_name="Active")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Monitoring Schedule"
        verbose_name_plural = "Monitoring Schedules"

    def __str__(self):
        return f"Schedule {self.id} — {self.customer.full_name} @ {self.time}"


# ──────────────────────────────────────────────
#  ALERT
# ──────────────────────────────────────────────


class Alert(models.Model):
    class Status(models.TextChoices):
        ALERT_RECEIVED = "ALERT_RECEIVED", "Alert Received"
        CALLING_BACK = "CALLING_BACK", "Calling Back"
        FALSE_ALERT = "FALSE_ALERT", "False Alert"
        NO_ASSISTANCE = "NO_ASSISTANCE", "No Assistance Needed"
        ASSISTANCE_NEEDED = "ASSISTANCE_NEEDED", "Assistance Needed"
        NO_REPLY = "NO_REPLY", "No Reply"
        ESCALATING = "ESCALATING", "Escalating"
        INTERVENTION_ACTIVE = "INTERVENTION_ACTIVE", "Intervention Active"
        FOLLOW_UP = "FOLLOW_UP", "Follow Up"
        RESOLVED = "RESOLVED", "Resolved"
        CLOSED = "CLOSED", "Closed"
        MANAGER_INTERVENTION = "MANAGER_INTERVENTION", "Manager Intervention"

    class Severity(models.TextChoices):
        LOW = "LOW", "Low"
        MEDIUM = "MEDIUM", "Medium"
        HIGH = "HIGH", "High"
        VITAL = "VITAL", "Vital"

    # ── Valid workflow transitions ──────────────
    VALID_TRANSITIONS = {
        Status.ALERT_RECEIVED: [Status.CALLING_BACK, Status.MANAGER_INTERVENTION],
        Status.CALLING_BACK: [
            Status.FALSE_ALERT,
            Status.NO_ASSISTANCE,
            Status.ASSISTANCE_NEEDED,
            Status.NO_REPLY,
            Status.MANAGER_INTERVENTION,
        ],
        Status.FALSE_ALERT: [Status.CLOSED],
        Status.NO_ASSISTANCE: [Status.CLOSED],
        Status.ASSISTANCE_NEEDED: [
            Status.ESCALATING,
            Status.MANAGER_INTERVENTION,
        ],
        Status.NO_REPLY: [
            Status.ESCALATING,
            Status.MANAGER_INTERVENTION,
        ],
        Status.ESCALATING: [
            Status.INTERVENTION_ACTIVE,
            Status.MANAGER_INTERVENTION,
        ],
        Status.INTERVENTION_ACTIVE: [
            Status.FOLLOW_UP,
            Status.RESOLVED,
            Status.MANAGER_INTERVENTION,
        ],
        Status.FOLLOW_UP: [
            Status.RESOLVED,
            Status.MANAGER_INTERVENTION,
        ],
        Status.RESOLVED: [Status.CLOSED],
        Status.CLOSED: [],  # Terminal state
        Status.MANAGER_INTERVENTION: [
            Status.ESCALATING,
            Status.INTERVENTION_ACTIVE,
            Status.FOLLOW_UP,
            Status.RESOLVED,
        ],
    }

    TIMEOUT_SETTINGS = {
        "ALERT_RECEIVED_UNASSIGNED": 30,
        "CALLBACK_TIMEOUT": 90,
        "RESOLVED_AUTO_CLOSE": 300,  # 5 minutes
        "HEARTBEAT_MISSING": 300,  # 5 minutes
    }

    status = models.CharField(
        max_length=30,
        choices=Status.choices,
        default=Status.ALERT_RECEIVED,
        verbose_name="Status",
    )
    probe_device = models.ForeignKey(
        ProbeDevice,
        on_delete=models.SET_NULL,
        null=True,
        related_name="alerts",
        verbose_name="Probe Device",
    )
    customer = models.ForeignKey(
        Customer,
        on_delete=models.CASCADE,
        related_name="alerts",
        verbose_name="Beneficiary",
    )
    contract = models.ForeignKey(
        Contract,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="alerts",
        verbose_name="Contract",
    )
    assigned_pool = models.ForeignKey(
        OperatorPool,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="alerts",
        verbose_name="Assigned Pool",
    )
    assigned_operator = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_alerts",
        verbose_name="Assigned Operator",
    )
    severity = models.CharField(
        max_length=10,
        choices=Severity.choices,
        null=True,
        blank=True,
        verbose_name="Severity",
    )
    location = models.CharField(
        max_length=255, blank=True, default="", verbose_name="Location Description"
    )
    latitude = models.FloatField(null=True, blank=True, verbose_name="Latitude")
    longitude = models.FloatField(null=True, blank=True, verbose_name="Longitude")
    callback_started_at = models.DateTimeField(
        null=True, blank=True, verbose_name="Callback Started At"
    )
    resolved_at = models.DateTimeField(
        null=True, blank=True, verbose_name="Resolved At"
    )
    closed_at = models.DateTimeField(
        null=True, blank=True, verbose_name="Closed At"
    )
    escalation_step = models.PositiveIntegerField(
        default=0, verbose_name="Escalation Step"
    )
    escalation_plan_snapshot = models.JSONField(
        default=list,
        blank=True,
        verbose_name="Escalation Plan Snapshot",
        help_text="Frozen copy of the escalation plan at alert creation time.",
    )
    intervention_notes = models.TextField(
        blank=True, default="", verbose_name="Intervention Notes"
    )
    resolution_notes = models.TextField(
        blank=True, default="", verbose_name="Resolution Notes"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Alert"
        verbose_name_plural = "Alerts"
        ordering = ["-created_at"]

    def __str__(self):
        return f"Alert #{self.id} — {self.customer.full_name} ({self.get_status_display()})"

    # ── Status Transition Core ──────────────────

    def transition_to(self, new_status, user=None, notes=""):
        """
        Safely transition the alert to a new status.
        Records an AlertHistory entry for audit trail.
        Returns True if successful, raises ValueError if invalid.
        """
        if new_status not in self.VALID_TRANSITIONS.get(self.status, []):
            raise ValueError(
                f"Invalid transition: {self.status} → {new_status}. "
                f"Allowed: {self.VALID_TRANSITIONS.get(self.status, [])}"
            )

        old_status = self.status
        self.status = new_status

        # Set timestamps based on new status
        if new_status == self.Status.RESOLVED:
            self.resolved_at = timezone.now()
        elif new_status == self.Status.CLOSED:
            self.closed_at = timezone.now()

        self.save()

        AlertHistory.objects.create(
            alert=self,
            changed_by=user,
            from_status=old_status,
            to_status=new_status,
            notes=notes,
        )

        return True

    # ── Workflow Actions ────────────────────────

    def start_callback(self, operator, notes=""):
        """Operator starts callback to beneficiary. ALERT_RECEIVED → CALLING_BACK."""
        self.callback_started_at = timezone.now()
        self.assigned_operator = operator
        self.transition_to(self.Status.CALLING_BACK, user=operator, notes=notes)
        return self

    def mark_false_alert(self, operator, notes=""):
        """Beneficiary confirmed accidental press. CALLING_BACK → FALSE_ALERT → CLOSED."""
        self.transition_to(self.Status.FALSE_ALERT, user=operator, notes=notes)
        self.transition_to(self.Status.CLOSED, user=operator, notes=notes)
        return self

    def mark_no_assistance(self, operator, notes=""):
        """Beneficiary answered, no help needed. CALLING_BACK → NO_ASSISTANCE → CLOSED."""
        self.transition_to(self.Status.NO_ASSISTANCE, user=operator, notes=notes)
        self.transition_to(self.Status.CLOSED, user=operator, notes=notes)
        return self

    def mark_assistance_needed(self, operator, severity, notes=""):
        """
        Beneficiary needs help. CALLING_BACK → ASSISTANCE_NEEDED.
        If VITAL severity, auto-escalate immediately.
        """
        if severity not in [s.value for s in self.Severity]:
            raise ValueError(f"Invalid severity: {severity}")

        self.severity = severity

        self.transition_to(
            self.Status.ASSISTANCE_NEEDED,
            user=operator,
            notes=notes or f"Severity: {severity}",
        )

        # Auto-escalate if VITAL severity
        if severity == self.Severity.VITAL:
            from emergency.services.escalation_engine import EscalationEngine
            EscalationEngine.start(self)

        return self

    def mark_no_reply(self, operator=None, notes=""):
        """
        Beneficiary did not answer within timeout.
        CALLING_BACK → NO_REPLY → auto-trigger EscalationEngine.
        """
        self.transition_to(self.Status.NO_REPLY, user=operator, notes=notes)

        # Auto-trigger escalation
        from emergency.services.escalation_engine import EscalationEngine
        EscalationEngine.start(self)

        return self

    def escalate(self, user=None, notes=""):
        """
        ASSISTANCE_NEEDED → ESCALATING (operator clicked Escalate).
        Also used for NO_REPLY → ESCALATING (auto).
        """
        self.transition_to(self.Status.ESCALATING, user=user, notes=notes)
        from emergency.services.escalation_engine import EscalationEngine
        EscalationEngine.start(self)
        return self

    def resolve(self, user, notes=""):
        """
        Mark alert as resolved. Transitions to RESOLVED.
        From: INTERVENTION_ACTIVE, FOLLOW_UP, or MANAGER_INTERVENTION.
        """
        self.resolution_notes = notes
        self.save(update_fields=["resolution_notes"])
        self.transition_to(self.Status.RESOLVED, user=user, notes=notes)
        return self

    def close(self, user=None, notes=""):
        """
        Close the alert. RESOLVED → CLOSED.
        Can also be used for auto-close after 5-minute timeout.
        """
        self.transition_to(self.Status.CLOSED, user=user, notes=notes)
        return self

    def manager_take_over(self, manager, notes=""):
        """
        Manager takes over an alert from any non-terminal state.
        Any active status → MANAGER_INTERVENTION.
        """
        terminal_statuses = {self.Status.CLOSED}
        if self.status in terminal_statuses:
            raise ValueError(f"Cannot take over alert in terminal status: {self.status}")

        old_status = self.status
        self.status = self.Status.MANAGER_INTERVENTION
        self.assigned_operator = manager
        self.save()

        AlertHistory.objects.create(
            alert=self,
            changed_by=manager,
            from_status=old_status,
            to_status=self.Status.MANAGER_INTERVENTION,
            notes=notes or "Manager intervention",
        )

        return self


# ──────────────────────────────────────────────
#  ALERT HISTORY (audit trail)
# ──────────────────────────────────────────────


class AlertHistory(models.Model):
    alert = models.ForeignKey(
        Alert, on_delete=models.CASCADE, related_name="history"
    )
    changed_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, verbose_name="Changed By"
    )
    from_status = models.CharField(
        max_length=30, blank=True, default="", verbose_name="From Status"
    )
    to_status = models.CharField(
        max_length=30, verbose_name="To Status"
    )
    changed_at = models.DateTimeField(auto_now_add=True, verbose_name="Changed At")
    notes = models.TextField(blank=True, default="", verbose_name="Notes")

    class Meta:
        verbose_name = "Alert History"
        verbose_name_plural = "Alert Histories"
        ordering = ["changed_at"]

    def __str__(self):
        return f"#{self.alert.id} {self.from_status} → {self.to_status} @ {self.changed_at}"


# ──────────────────────────────────────────────
#  INVOICE
# ──────────────────────────────────────────────


class Invoice(models.Model):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        SENT = "SENT", "Sent"
        PAID = "PAID", "Paid"
        OVERDUE = "OVERDUE", "Overdue"
        CANCELLED = "CANCELLED", "Cancelled"

    contract = models.ForeignKey(
        Contract, on_delete=models.CASCADE, related_name="invoices"
    )
    period_start = models.DateField(verbose_name="Period Start")
    period_end = models.DateField(verbose_name="Period End")
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0)],
        verbose_name="Amount",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.DRAFT,
        verbose_name="Status",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True, verbose_name="Sent At")

    class Meta:
        verbose_name = "Invoice"
        verbose_name_plural = "Invoices"

    def __str__(self):
        return f"Invoice #{self.id} — {self.contract} ({self.get_status_display()})"


# ──────────────────────────────────────────────
#  PAYMENT
# ──────────────────────────────────────────────


class Payment(models.Model):
    class Method(models.TextChoices):
        BANK_TRANSFER = "BANK_TRANSFER", "Bank Transfer"
        CASH = "CASH", "Cash"
        CREDIT_CARD = "CREDIT_CARD", "Credit Card"
        OTHER = "OTHER", "Other"

    invoice = models.ForeignKey(
        Invoice, on_delete=models.CASCADE, related_name="payments"
    )
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0)],
        verbose_name="Amount",
    )
    method = models.CharField(
        max_length=20,
        choices=Method.choices,
        default=Method.BANK_TRANSFER,
        verbose_name="Payment Method",
    )
    reference = models.CharField(
        max_length=100, blank=True, default="", verbose_name="Reference"
    )
    recorded_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name="recorded_payments",
        verbose_name="Recorded By",
    )
    paid_at = models.DateTimeField(auto_now_add=True, verbose_name="Paid At")
    notes = models.TextField(blank=True, default="", verbose_name="Notes")

    class Meta:
        verbose_name = "Payment"
        verbose_name_plural = "Payments"

    def __str__(self):
        return f"Payment #{self.id} — {self.amount} on Invoice #{self.invoice_id}"
