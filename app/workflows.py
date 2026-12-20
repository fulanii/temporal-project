from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ActivityError, ApplicationError

with workflow.unsafe.imports_passed_through():
    from activities import charge_payment, refund, send_receipt, update_order
    from models import PaymentParams


@workflow.defn
class PaymentWorkflow:
    """
    charge -> update order (refund if fails) -> send receipt
    """

    @workflow.run
    async def run(
        self, name: str, order_id: str, email: str, payment_token: str
    ) -> str:

        update_order_retry_policy = RetryPolicy(
            maximum_attempts=2, non_retryable_error_types=["InvalidOrderError"]
        )

        charge_id = await workflow.execute_activity(
            charge_payment,
            PaymentParams(name=name, payment_token=payment_token),
            start_to_close_timeout=timedelta(seconds=10),
        )

        try:
            await workflow.execute_activity(
                update_order,
                PaymentParams(name=name, order_id=order_id),
                retry_policy=update_order_retry_policy,
                start_to_close_timeout=timedelta(seconds=10),
            )

        except ActivityError as e:
            await workflow.execute_activity(
                refund,
                PaymentParams(name=name, order_id=order_id),
                start_to_close_timeout=timedelta(seconds=10),
            )
            raise ApplicationError("order update failed, payment refunded") from e

        receipt_id = await workflow.execute_activity(
            send_receipt,
            PaymentParams(
                name=name, email=email, order_id=order_id, charge_id=charge_id
            ),
            start_to_close_timeout=timedelta(seconds=10),
        )

        return receipt_id
