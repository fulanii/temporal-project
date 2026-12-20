from dataclasses import dataclass


@dataclass
class PaymentParams:
    name: str
    email: str | None = None
    order_id: str | None = None
    payment_token: str | None = None
    charge_id: str | None = None
