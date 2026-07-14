"""
Escalation Engine — executes a contract's escalation plan step by step.

The engine reads the frozen escalation_plan_snapshot from an Alert and
executes steps sequentially. Each step has a timeout; if not confirmed
complete within the timeout, the engine auto-advances to the next step
(via a background task or management command polling).
"""

from math import asin, cos, radians, sin, sqrt

from ..models import (
    Alert,
    AlertHistory,
    CustomerNeighbor,
    CustomerRelative,
    NearAmbulance,
    NearHospital,
)


def _haversine_km(lat1, lon1, lat2, lon2):
    """Calculate distance in km between two GPS coordinates."""
    R = 6371
    dlat = radians(lat2 - lat1)
    dlon = radians(lon2 - lon1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon / 2) ** 2
    c = 2 * asin(sqrt(a))
    return R * c


def _find_nearest_ambulance(lat, lon, max_radius_km=10):
    """Find the nearest ambulance service within radius."""
    nearest = None
    nearest_dist = float("inf")
    for amb in NearAmbulance.objects.filter(is_24h=True):
        dist = _haversine_km(lat, lon, amb.latitude, amb.longitude)
        if dist <= max_radius_km and dist < nearest_dist:
            nearest = amb
            nearest_dist = dist
    return nearest, nearest_dist


def _find_nearest_hospital(lat, lon, max_radius_km=10):
    """Find the nearest hospital within radius."""
    nearest = None
    nearest_dist = float("inf")
    for hosp in NearHospital.objects.all():
        dist = _haversine_km(lat, lon, hosp.latitude, hosp.longitude)
        if dist <= max_radius_km and dist < nearest_dist:
            nearest = hosp
            nearest_dist = dist
    return nearest, nearest_dist


class EscalationEngine:
    """Executes escalation plan steps for an alert, one step at a time."""

    @classmethod
    def start(cls, alert: Alert) -> Alert:
        """
        Begin escalation for an alert. Transitions to ESCALATING and
        executes the first step. Calls run_all() to process all steps.
        """
        if alert.status not in (
            Alert.Status.ASSISTANCE_NEEDED,
            Alert.Status.NO_REPLY,
            Alert.Status.ESCALATING,
        ):
            return alert

        if alert.status != Alert.Status.ESCALATING:
            alert.status = Alert.Status.ESCALATING
            alert.escalation_step = 0
            alert.save()

        # Execute all steps synchronously (MVP behavior)
        cls.run_all(alert)
        return alert

    @classmethod
    def run_all(cls, alert: Alert) -> Alert:
        """Execute all remaining escalation steps synchronously."""
        while alert.status == Alert.Status.ESCALATING:
            cls.advance(alert)
        return alert

    @classmethod
    def advance(cls, alert: Alert) -> Alert:
        """
        Execute ONE pending escalation step on an alert.
        Safe to call repeatedly — if all steps are done, transitions
        to INTERVENTION_ACTIVE or MANAGER_INTERVENTION.
        
        In production, this would be called by a background worker
        after the step's timeout expires. For MVP, run_all() loops
        through all steps synchronously.
        """
        if alert.status != Alert.Status.ESCALATING:
            return alert

        snapshot = alert.escalation_plan_snapshot
        step_index = alert.escalation_step

        if step_index >= len(snapshot):
            # All steps exhausted
            cls._finish(alert)
            return alert

        # Execute the current step
        step = snapshot[step_index]
        result_notes = cls._execute_action(alert, step)

        if result_notes:
            alert.intervention_notes = (
                alert.intervention_notes + f"\n[Step {step_index + 1}] {result_notes}"
                if alert.intervention_notes
                else f"[Step {step_index + 1}] {result_notes}"
            )

        # If NOTIFY_MANAGER was triggered, _execute_action already handled it
        if alert.status == Alert.Status.MANAGER_INTERVENTION:
            alert.save()
            return alert

        # Advance step counter
        alert.escalation_step = step_index + 1
        alert.save()

        AlertHistory.objects.create(
            alert=alert,
            changed_by=None,
            from_status=Alert.Status.ESCALATING,
            to_status=Alert.Status.ESCALATING,
            notes=f"Step {step_index + 1}/{len(snapshot)} completed: {result_notes}",
        )

        return alert

    @classmethod
    def _execute_action(cls, alert: Alert, step: dict) -> str:
        """Execute a single escalation step action. Returns a result description string."""
        action = step.get("action", "")
        notes_parts = []

        if action == "CALL_CUSTOMER":
            phone = alert.customer.phone_primary
            notes_parts.append(
                f"CALL_CUSTOMER: Call {alert.customer.full_name} at {phone}"
            )

        elif action == "CALL_RELATIVE":
            relative = (
                CustomerRelative.objects.filter(customer=alert.customer)
                .order_by("priority")
                .first()
            )
            if relative:
                notes_parts.append(
                    f"CALL_RELATIVE: Call {relative.name} at {relative.phone}"
                )
            else:
                notes_parts.append("CALL_RELATIVE: No relatives found. Skipping.")

        elif action == "CALL_NEIGHBOR":
            neighbor = (
                CustomerNeighbor.objects.filter(customer=alert.customer)
                .order_by("priority")
                .first()
            )
            if neighbor:
                notes_parts.append(
                    f"CALL_NEIGHBOR: Call {neighbor.name} at {neighbor.phone}"
                )
            else:
                notes_parts.append("CALL_NEIGHBOR: No neighbors found. Skipping.")

        elif action == "DISPATCH_AMBULANCE":
            lat = alert.latitude or alert.customer.latitude
            lon = alert.longitude or alert.customer.longitude
            if lat and lon:
                ambulance, dist = _find_nearest_ambulance(lat, lon)
                if ambulance:
                    notes_parts.append(
                        f"DISPATCH_AMBULANCE: Dispatch {ambulance.name} "
                        f"({dist:.1f} km away) — Phone: {ambulance.phone}"
                    )
                else:
                    notes_parts.append(
                        "DISPATCH_AMBULANCE: No ambulance in range. Skipping."
                    )
            else:
                notes_parts.append("DISPATCH_AMBULANCE: No location data. Skipping.")

        elif action == "DISPATCH_HOSPITAL":
            lat = alert.latitude or alert.customer.latitude
            lon = alert.longitude or alert.customer.longitude
            if lat and lon:
                hospital, dist = _find_nearest_hospital(lat, lon)
                if hospital:
                    notes_parts.append(
                        f"DISPATCH_HOSPITAL: Alert {hospital.name} "
                        f"({dist:.1f} km away) — Phone: {hospital.phone}"
                    )
                else:
                    notes_parts.append(
                        "DISPATCH_HOSPITAL: No hospital in range. Skipping."
                    )
            else:
                notes_parts.append("DISPATCH_HOSPITAL: No location data. Skipping.")

        elif action == "NOTIFY_MANAGER":
            alert.status = Alert.Status.MANAGER_INTERVENTION
            alert.save()
            AlertHistory.objects.create(
                alert=alert,
                changed_by=None,
                from_status=Alert.Status.ESCALATING,
                to_status=Alert.Status.MANAGER_INTERVENTION,
                notes="Escalation: NOTIFY_MANAGER step. Manager intervention required.",
            )
            return "NOTIFY_MANAGER: Pool manager notified."

        else:
            notes_parts.append(f"Unknown action: {action}. Skipping.")

        return "; ".join(notes_parts)

    @classmethod
    def _finish(cls, alert: Alert) -> None:
        """All escalation steps exhausted — transition to INTERVENTION_ACTIVE."""
        alert.status = Alert.Status.INTERVENTION_ACTIVE
        alert.save()
        AlertHistory.objects.create(
            alert=alert,
            changed_by=None,
            from_status=Alert.Status.ESCALATING,
            to_status=Alert.Status.INTERVENTION_ACTIVE,
            notes="All escalation steps completed. Intervention active.",
        )
