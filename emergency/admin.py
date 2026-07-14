from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.utils.translation import gettext_lazy as _

from .models import (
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


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("username", "email", "role", "phone", "is_staff", "is_active")
    list_filter = ("role", "is_staff", "is_active")
    search_fields = ("username", "email", "phone")

    fieldsets = (
        (None, {"fields": ("username", "password")}),
        (
            _("Personal info"),
            {"fields": ("first_name", "last_name", "email", "phone")},
        ),
        (
            _("Permissions"),
            {
                "fields": (
                    "role",
                    "is_active",
                    "is_staff",
                    "is_superuser",
                    "groups",
                    "user_permissions",
                ),
            },
        ),
        (_("Important dates"), {"fields": ("last_login", "date_joined")}),
    )

    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("username", "email", "password1", "password2", "role"),
            },
        ),
    )


# ──────────────────────────────────────────────
#  OPERATOR POOL
# ──────────────────────────────────────────────


@admin.register(OperatorPool)
class OperatorPoolAdmin(admin.ModelAdmin):
    list_display = ("name", "manager", "max_concurrent_alerts", "is_active", "created_at")
    list_filter = ("is_active",)
    search_fields = ("name",)
    filter_horizontal = ("operators",)


# ──────────────────────────────────────────────
#  CUSTOMER (BENEFICIARY)
# ──────────────────────────────────────────────


class CustomerRelativeInline(admin.TabularInline):
    model = CustomerRelative
    extra = 1


class CustomerNeighborInline(admin.TabularInline):
    model = CustomerNeighbor
    extra = 1


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ("full_name", "phone_primary", "contractor", "is_active", "created_at")
    list_filter = ("is_active", "language_preference")
    search_fields = ("full_name", "phone_primary", "phone_secondary")
    inlines = [CustomerRelativeInline, CustomerNeighborInline]


# ──────────────────────────────────────────────
#  CONTRACT
# ──────────────────────────────────────────────


@admin.register(Contract)
class ContractAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "beneficiary",
        "contractor",
        "service_level",
        "monthly_fee",
        "payment_status",
        "is_active",
        "start_date",
        "end_date",
    )
    list_filter = ("service_level", "payment_status", "is_active")
    search_fields = ("beneficiary__full_name", "contractor__username")


# ──────────────────────────────────────────────
#  CUSTOMER RELATIVE
# ──────────────────────────────────────────────


@admin.register(CustomerRelative)
class CustomerRelativeAdmin(admin.ModelAdmin):
    list_display = ("name", "phone", "relationship", "priority", "has_key", "customer")
    list_filter = ("has_key",)
    search_fields = ("name", "phone")


# ──────────────────────────────────────────────
#  CUSTOMER NEIGHBOR
# ──────────────────────────────────────────────


@admin.register(CustomerNeighbor)
class CustomerNeighborAdmin(admin.ModelAdmin):
    list_display = ("name", "phone", "priority", "has_key", "customer")
    list_filter = ("has_key",)
    search_fields = ("name", "phone")


# ──────────────────────────────────────────────
#  NEAR AMBULANCE
# ──────────────────────────────────────────────


@admin.register(NearAmbulance)
class NearAmbulanceAdmin(admin.ModelAdmin):
    list_display = ("name", "phone", "service_radius_km", "is_24h")
    list_filter = ("is_24h",)
    search_fields = ("name",)


# ──────────────────────────────────────────────
#  NEAR HOSPITAL
# ──────────────────────────────────────────────


@admin.register(NearHospital)
class NearHospitalAdmin(admin.ModelAdmin):
    list_display = ("name", "phone", "service_radius_km", "has_trauma_unit", "has_cardiac_unit")
    list_filter = ("has_trauma_unit", "has_cardiac_unit")
    search_fields = ("name",)


# ──────────────────────────────────────────────
#  PROBE DEVICE
# ──────────────────────────────────────────────


@admin.register(ProbeDevice)
class ProbeDeviceAdmin(admin.ModelAdmin):
    list_display = ("device_id", "device_type", "customer", "is_online", "battery_level", "last_heartbeat", "is_active")
    list_filter = ("device_type", "is_online", "is_active")
    search_fields = ("device_id",)
    readonly_fields = ("auth_token", "created_at", "updated_at")


# ──────────────────────────────────────────────
#  MONITORING SCHEDULE
# ──────────────────────────────────────────────


@admin.register(MonitoringSchedule)
class MonitoringScheduleAdmin(admin.ModelAdmin):
    list_display = ("customer", "time", "days_of_week", "next_scheduled_check", "is_active")
    list_filter = ("is_active",)
    search_fields = ("customer__full_name",)


# ──────────────────────────────────────────────
#  ALERT
# ──────────────────────────────────────────────


class AlertHistoryInline(admin.TabularInline):
    model = AlertHistory
    readonly_fields = ("changed_by", "from_status", "to_status", "changed_at", "notes")
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(Alert)
class AlertAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "status",
        "customer",
        "severity",
        "assigned_pool",
        "assigned_operator",
        "created_at",
    )
    list_filter = ("status", "severity", "created_at")
    search_fields = ("customer__full_name",)
    readonly_fields = ("created_at", "updated_at", "resolved_at", "closed_at")
    inlines = [AlertHistoryInline]

    fieldsets = (
        (None, {"fields": ("status", "severity")}),
        ("Assignment", {"fields": ("assigned_pool", "assigned_operator")}),
        (
            "Details",
            {
                "fields": (
                    "probe_device",
                    "customer",
                    "contract",
                    "location",
                    "latitude",
                    "longitude",
                )
            },
        ),
        (
            "Callback",
            {"fields": ("callback_started_at",)},
        ),
        (
            "Escalation",
            {
                "fields": (
                    "escalation_step",
                    "escalation_plan_snapshot",
                )
            },
        ),
        (
            "Notes",
            {"fields": ("intervention_notes", "resolution_notes")},
        ),
        (
            "Timestamps",
            {"fields": ("created_at", "updated_at", "resolved_at", "closed_at")},
        ),
    )


# ──────────────────────────────────────────────
#  ALERT HISTORY
# ──────────────────────────────────────────────


@admin.register(AlertHistory)
class AlertHistoryAdmin(admin.ModelAdmin):
    list_display = ("alert", "from_status", "to_status", "changed_by", "changed_at")
    list_filter = ("from_status", "to_status", "changed_at")
    search_fields = ("alert__id",)
    readonly_fields = ("alert", "changed_by", "from_status", "to_status", "changed_at", "notes")

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


# ──────────────────────────────────────────────
#  INVOICE
# ──────────────────────────────────────────────


class PaymentInline(admin.TabularInline):
    model = Payment
    readonly_fields = ("paid_at",)
    extra = 0


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ("id", "contract", "period_start", "period_end", "amount", "status", "created_at")
    list_filter = ("status",)
    search_fields = ("contract__beneficiary__full_name",)
    inlines = [PaymentInline]


# ──────────────────────────────────────────────
#  PAYMENT
# ──────────────────────────────────────────────


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("id", "invoice", "amount", "method", "reference", "recorded_by", "paid_at")
    list_filter = ("method",)
    search_fields = ("reference",)
    readonly_fields = ("paid_at",)
