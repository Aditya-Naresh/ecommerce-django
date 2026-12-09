"""Minimal PayPal REST client (OAuth, capture lookup, refund)."""

import uuid
from decimal import Decimal

import requests
from django.conf import settings

TIMEOUT = 15


class PayPalError(Exception):
    pass


def is_configured() -> bool:
    return bool(settings.PAYPAL_CLIENT_ID and settings.PAYPAL_CLIENT_SECRET)


def _access_token() -> str:
    response = requests.post(
        f"{settings.PAYPAL_API_BASE}/v1/oauth2/token",
        data={"grant_type": "client_credentials"},
        auth=(settings.PAYPAL_CLIENT_ID, settings.PAYPAL_CLIENT_SECRET),
        headers={"Accept": "application/json"},
        timeout=TIMEOUT,
    )
    if response.status_code != 200:
        raise PayPalError("Could not authenticate with PayPal")
    return response.json()["access_token"]


def _headers(**extra):
    return {"Content-Type": "application/json", "Authorization": f"Bearer {_access_token()}", **extra}


def verify_capture(capture_id: str, expected_amount: Decimal) -> None:
    """Raise PayPalError unless ``capture_id`` is a completed capture of ``expected_amount``."""
    response = requests.get(
        f"{settings.PAYPAL_API_BASE}/v2/payments/captures/{capture_id}", headers=_headers(), timeout=TIMEOUT
    )
    if response.status_code != 200:
        raise PayPalError("Unknown PayPal capture")
    data = response.json()
    if data.get("status") != "COMPLETED":
        raise PayPalError("Payment not completed")
    if Decimal(data["amount"]["value"]) != Decimal(expected_amount).quantize(Decimal("0.01")):
        raise PayPalError("Paid amount does not match the order total")


def refund_capture(capture_id: str, amount: Decimal, invoice_id: str) -> None:
    response = requests.post(
        f"{settings.PAYPAL_API_BASE}/v2/payments/captures/{capture_id}/refund",
        headers=_headers(**{"PayPal-Request-Id": str(uuid.uuid4()), "Prefer": "return=representation"}),
        json={
            "amount": {"value": f"{Decimal(amount):.2f}", "currency_code": "USD"},
            "invoice_id": invoice_id,
            "note_to_payer": "Cancelled order",
        },
        timeout=TIMEOUT,
    )
    if response.status_code != 201:
        raise PayPalError("PayPal refused the refund")
