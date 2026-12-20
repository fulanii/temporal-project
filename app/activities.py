import asyncio
import random

from custom_exception import InvalidOrderError
from models import PaymentParams
from temporalio import activity


@activity.defn
async def charge_payment(params: PaymentParams) -> str:
    """Simulates charging the user's payment (usually Stripe), with a 30% chance of failure."""
    await asyncio.sleep(3)

    if random.random() < 0.30:
        raise RuntimeError

    print(f"Charged {params.name} $5")

    return f"{params.name}--CHARGE-{params.payment_token}"


@activity.defn
async def update_order(params: PaymentParams) -> bool:
    """Simulates marking the user's order as paid in the database, with a 3% chance of failure."""
    await asyncio.sleep(5)

    if random.random() < 0.03:
        raise RuntimeError
    elif random.random() < 0.01:
        raise InvalidOrderError

    print(f"Updated user {params.name} order to paid")

    return True


@activity.defn
async def send_receipt(params: PaymentParams) -> bool:
    """Simulates sending the order confirmation email (e.g. Resend / AWS SES), with a 40% chance of failure."""
    await asyncio.sleep(2)

    if random.random() < 0.40:
        raise RuntimeError

    print(f"Send user: {params.name} order confimation to email: {params.email}")

    return True


@activity.defn
async def refund(params: PaymentParams) -> str:
    """Simulates refunding the user's payment when the order update fails, with a 10% chance of failure."""
    await asyncio.sleep(1)

    if random.random() < 0.10:
        raise RuntimeError

    print(
        f"User {params.name} charge: {params.charge_id}, order refunded update failed"
    )

    return f"{params.name}-ORDER-REFUND-{params.order_id}"
