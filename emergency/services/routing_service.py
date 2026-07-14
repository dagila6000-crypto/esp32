"""
Alert Routing Service — routes probe alerts to appropriate pools and operators.

Routing rules:
1. Look up ProbeDevice by device_id (must be active and assigned to a beneficiary).
2. Look up beneficiary's active contract (must be active and not suspended).
3. If contract has preferred_pool, route to that pool.
4. Otherwise, calculate load across all active pools and route to least-loaded.
5. Within pool, assign to operator with lowest active alert count.
6. If no operator available, alert sits unassigned in pool queue.
"""

from typing import Optional

from ..models import Alert, AlertHistory, Contract, Customer, OperatorPool, ProbeDevice, User


class AlertRouter:
    """Routes incoming probe alerts to pools and operators."""

    @staticmethod
    def route_alert(probe_device: ProbeDevice, severity: str = None) -> Alert:
        """
        Route an alert from a probe device through the system.
        Returns an Alert object (saved).
        """
        # 1. Validate probe device
        if not probe_device.is_active:
            raise ValueError(f"Probe device {probe_device.device_id} is not active.")

        customer = probe_device.customer
        if not customer:
            raise ValueError(
                f"Probe device {probe_device.device_id} is not assigned to any beneficiary."
            )

        # 2. Find active contract
        contract = (
            Contract.objects.filter(
                beneficiary=customer,
                is_active=True,
            )
            .exclude(payment_status=Contract.PaymentStatus.SUSPENDED)
            .first()
        )

        if not contract:
            # No valid contract found — log rejection
            rejected_alert = Alert.objects.create(
                probe_device=probe_device,
                customer=customer,
                contract=None,
                status=Alert.Status.CLOSED,
                severity=severity,
            )
            AlertHistory.objects.create(
                alert=rejected_alert,
                changed_by=None,
                from_status="",
                to_status=Alert.Status.CLOSED,
                notes=f"No valid active contract found for {customer.full_name}. Alert rejected.",
            )
            return rejected_alert

        # 3. Determine pool
        pool = AlertRouter._select_pool(contract)

        # 4. Determine operator within pool
        operator = AlertRouter._select_operator(pool) if pool else None

        # 5. Create alert with frozen escalation plan
        alert = Alert.objects.create(
            probe_device=probe_device,
            customer=customer,
            contract=contract,
            assigned_pool=pool,
            assigned_operator=operator,
            severity=severity,
            status=Alert.Status.ALERT_RECEIVED,
            escalation_plan_snapshot=contract.escalation_plan,
        )

        # Record in history
        AlertHistory.objects.create(
            alert=alert,
            changed_by=None,
            from_status="",
            to_status=Alert.Status.ALERT_RECEIVED,
            notes=f"Alert routed to pool '{pool.name if pool else 'None'}' "
            f"{'and assigned to ' + str(operator) if operator else '(unassigned)'}",
        )

        return alert

    @staticmethod
    def _select_pool(contract: Contract) -> Optional[OperatorPool]:
        """
        Select the best pool for a contract's alerts.
        Uses preferred_pool if set, otherwise least-loaded pool.
        """
        if contract.preferred_pool and contract.preferred_pool.is_active:
            return contract.preferred_pool

        # Calculate load ratio for all active pools
        pools = OperatorPool.objects.filter(is_active=True)
        if not pools.exists():
            return None

        best_pool = None
        best_load = float("inf")

        for pool in pools:
            active_count = Alert.objects.filter(
                assigned_pool=pool,
            ).exclude(
                status__in=[
                    Alert.Status.CLOSED,
                    Alert.Status.RESOLVED,
                    Alert.Status.FALSE_ALERT,
                    Alert.Status.NO_ASSISTANCE,
                ]
            ).count()

            load_ratio = active_count / max(pool.max_concurrent_alerts, 1)

            if load_ratio < best_load:
                best_load = load_ratio
                best_pool = pool

        return best_pool

    @staticmethod
    def _select_operator(pool: OperatorPool) -> Optional[User]:
        """
        Select the operator in a pool with the lowest active alert count.
        Returns None if no operators available.
        """
        if not pool:
            return None

        operators = pool.operators.filter(is_active=True)

        if not operators.exists():
            return None

        best_operator = None
        lowest_count = float("inf")

        for op in operators:
            active_count = Alert.objects.filter(
                assigned_operator=op,
            ).exclude(
                status__in=[
                    Alert.Status.CLOSED,
                    Alert.Status.RESOLVED,
                    Alert.Status.FALSE_ALERT,
                    Alert.Status.NO_ASSISTANCE,
                ]
            ).count()

            if active_count < lowest_count:
                lowest_count = active_count
                best_operator = op

        return best_operator
