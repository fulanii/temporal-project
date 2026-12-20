"""
Helper scripts that act like a payment provider sending webhooks.

Usage (from the project root, with the API running):
    python scripts/send_events.py                    # send one signed event
    python scripts/send_events.py --repeat 3         # same event 3 times (duplicate test)
    python scripts/send_events.py --bad-signature    # expect 401
    python scripts/send_events.py --amount 2500
"""

import argparse
import hashlib
import hmac
import json
import os
import uuid

import httpx
from dotenv import load_dotenv

load_dotenv()


class WebhookScripts:
    """Builds, signs and sends payment webhook events to the API."""

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8000",
        endpoint: str = "/webhook/payment",
        secret: str | None = None,
    ):
        self.base_url = base_url
        self.endpoint = endpoint
        self.secret = secret or os.getenv("SECRET_KEY")

        if not self.secret:
            raise RuntimeError("SECRET_KEY is not set (add it to .env)")


    def build_event(self, amount: float = 49.99, **overrides) -> dict:
        """Returns a fake payment event. Pass keyword args to override any field."""

        event = {
            "event_id": f"evt_{uuid.uuid4().hex[:12]}",
            "name": "Yassine",
            "email": "test@example.com",
            "order_id": f"ord_{uuid.uuid4().hex[:8]}",
            "payment_token": "pm_test_123456",
            "amount": amount,
        }

        event.update(overrides)
        return event


    def to_body(self, event: dict) -> bytes:
        """Serializes the event to the exact bytes that get signed and sent."""

        return json.dumps(event, separators=(",", ":")).encode()


    def sign_body(self, body: bytes) -> str:
        """Returns the hex HMAC-SHA256 signature of the raw body."""

        return hmac.new(self.secret.encode(), body, hashlib.sha256).hexdigest()


    def send_request(self, body: bytes, signature: str | None) -> httpx.Response:
        """POSTs the raw body to the webhook with the X-Signature header."""

        headers = {"Content-Type": "application/json"}

        if signature is not None:
            headers["X-Signature"] = signature

        return httpx.post(
            f"{self.base_url}{self.endpoint}", content=body, headers=headers, timeout=10
        )


    def send_event(
        self, event: dict, repeat: int = 1, bad_signature: bool = False
    ) -> list[httpx.Response]:
        """Signs and sends one event, `repeat` times (same event_id each time)."""

        body = self.to_body(event)

        signature = "bad-signature" if bad_signature else self.sign_body(body)

        responses = []

        for i in range(1, repeat + 1):
            response = self.send_request(body, signature)
            print(f"[{i}/{repeat}] {response.status_code} {response.text}")
            responses.append(response)

        return responses


def main():
    parser = argparse.ArgumentParser(description="Send signed payment webhooks")
    parser.add_argument("--amount", type=float, default=49.99)
    parser.add_argument("--repeat", type=int, default=1, help="send the same event N times")
    parser.add_argument("--bad-signature", action="store_true", help="send a wrong signature")
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    args = parser.parse_args()

    scripts = WebhookScripts(base_url=args.url)
    event = scripts.build_event(amount=args.amount)
    print(f"Sending event {event['event_id']}")
    scripts.send_event(event, repeat=args.repeat, bad_signature=args.bad_signature)


if __name__ == "__main__":
    main()
