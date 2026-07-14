from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    AlertViewSet,
    ContractViewSet,
    CustomerViewSet,
    InvoiceViewSet,
    MonitoringScheduleViewSet,
    NearAmbulanceViewSet,
    NearHospitalViewSet,
    OperatorPoolViewSet,
    PaymentViewSet,
    ProbeDeviceViewSet,
    UserViewSet,
)

router = DefaultRouter()
router.register(r"users", UserViewSet)
router.register(r"pools", OperatorPoolViewSet)
router.register(r"customers", CustomerViewSet)
router.register(r"contracts", ContractViewSet)
router.register(r"probes", ProbeDeviceViewSet)
router.register(r"alerts", AlertViewSet)
router.register(r"invoices", InvoiceViewSet)
router.register(r"payments", PaymentViewSet)
router.register(r"ambulances", NearAmbulanceViewSet)
router.register(r"hospitals", NearHospitalViewSet)
router.register(r"schedules", MonitoringScheduleViewSet)

urlpatterns = [
    path("api/", include(router.urls)),
    path("api-auth/", include("rest_framework.urls", namespace="rest_framework")),
]
