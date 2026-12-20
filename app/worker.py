import asyncio

from temporalio import workflow
from temporalio.client import Client
from temporalio.worker import Worker

with workflow.unsafe.imports_passed_through():
    from activities import charge_payment, refund, send_receipt, update_order
    from workflows import PaymentWorkflow


async def main():
    client = await Client.connect("localhost:7233")
    worker = Worker(
        client,
        task_queue="payment-task-queue",
        workflows=[PaymentWorkflow],
        activities=[charge_payment, update_order, send_receipt, refund],
    )
    print("Worker started.")
    await worker.run()


if __name__ == "__main__":
    asyncio.run(main())
