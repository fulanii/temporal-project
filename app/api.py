import asyncio
import hashlib
import hmac
import os
import uuid
from typing import Annotated

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Request, status
from pydantic import BaseModel, EmailStr
from temporalio.client import Client

load_dotenv()

SECRET_KEY = os.getenv("SECRET_KEY")
app = FastAPI()


# data models
class PaymentEvent(BaseModel):
    name: str
    email: EmailStr
    event_id: str
    order_id: str
    payment_token: str
    amount: float


class PaymentEventResponse(BaseModel):
    status: str
    workflow_id: str


# temporal
async def temporal_client():
    client = await Client.connect("localhost:7233")
    return client


# endpoint
@app.post("/webhook/payment", response_model=PaymentEventResponse)
async def payments(
    request: Request,
    data: PaymentEvent,
    client: Annotated[str, Depends(temporal_client, scope="lifespan")],
    x_signature: Annotated[str | None, Header()] = None,
):
    """
    payments webhook endpoint.
    """
    if not x_signature:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing X-Signature header",
        )

    raw_body: bytes = await request.body()

    expected_mac = hmac.new(
        key=SECRET_KEY.encode("utf-8"),
        msg=raw_body,
        digestmod=hashlib.sha256,
    ).hexdigest()

    if not hmac.compare_digest(expected_mac, x_signature):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid signature",
        )

    result = await client.start_workflow(
        workflow="PaymentWorkflow",
        args=["Yassine", "ABC-123", "yassine@yassinecodes.dev", "pay_123456"],
        id=f"charge-user-workflow-{uuid.uuid4()}",
        task_queue="payment-task-queue",
    )

    return {"status": "started", "workflow_id": result.id}
