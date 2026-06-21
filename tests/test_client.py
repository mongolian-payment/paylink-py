"""Tests for PayLinkClient and AsyncPayLinkClient."""

import hashlib
import hmac
import json

import httpx
import pytest

from mongolian_payment_paylink import (
    AsyncPayLinkClient,
    CreateInvoiceInput,
    PayLinkClient,
    PayLinkConfig,
    PayLinkError,
    TransactionReportInput,
)

CONFIG = PayLinkConfig(
    base_url="https://pay-link.fiba.mn/api/v1",
    username="test-user",
    signature_key="test-key",
)


class Recorder:
    """MockTransport handler returning a fixed envelope and recording requests."""

    def __init__(self, response_code="RC000000", response=None):
        self.response_code = response_code
        self.response = response
        self.requests = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return httpx.Response(
            200,
            json={"response_code": self.response_code, "response": self.response},
        )


def _sync(rec) -> PayLinkClient:
    client = PayLinkClient(CONFIG)
    client._client = httpx.Client(transport=httpx.MockTransport(rec))
    return client


def _async(rec) -> AsyncPayLinkClient:
    client = AsyncPayLinkClient(CONFIG)
    client._client = httpx.AsyncClient(transport=httpx.MockTransport(rec))
    return client


def test_requires_signer():
    with pytest.raises(ValueError):
        PayLinkClient(PayLinkConfig(base_url="https://x", username="u"))


def test_create_invoice_maps_response_and_signs():
    rec = Recorder(
        response={
            "invid": "INV-1",
            "payment_link": "https://paylink.mn/p/INV-1",
            "status": "pending",
            "amount_total": 10000,
            "currency": "MNT",
        }
    )
    client = _sync(rec)
    invoice = client.create_invoice(
        CreateInvoiceInput(
            amount_total=10000,
            count_total=1,
            amount=10000,
            description="Order #1",
            merchant_ref="ORDER-1",
            fee_percent=1,
        )
    )
    assert invoice.invid == "INV-1"
    assert invoice.payment_link == "https://paylink.mn/p/INV-1"

    req = rec.requests[0]
    assert str(req.url) == "https://pay-link.fiba.mn/api/v1/external/process"
    assert req.headers["pc"] == "cu0900"
    assert req.headers["x-username"] == "test-user"

    body = req.content.decode()
    expected_sig = hmac.new(
        b"test-key", body.encode(), hashlib.sha256
    ).hexdigest()
    assert req.headers["x-signature"] == expected_sig

    assert json.loads(body) == {
        "amount_total": 10000,
        "count_total": 1,
        "amount": 10000,
        "txndesc": "Order #1",
        "merchant_ref": "ORDER-1",
        "fee_percent": 1,
    }


def test_custom_signer():
    rec = Recorder(response=[])
    client = PayLinkClient(
        PayLinkConfig(
            base_url=CONFIG.base_url, username="u", sign=lambda b: "custom-sig"
        )
    )
    client._client = httpx.Client(transport=httpx.MockTransport(rec))
    client.list_invoices()
    assert rec.requests[0].headers["x-signature"] == "custom-sig"


def test_transaction_report_pagination_defaults():
    rec = Recorder(response={"data": [], "total": 0})
    client = _sync(rec)
    client.transaction_report(TransactionReportInput(invoice_id=5))
    body = json.loads(rec.requests[0].content)
    assert body["skip"] == 0
    assert body["take"] == 20
    assert body["statusid"] is None
    assert body["invoice_id"] == 5


def test_non_success_code_raises():
    rec = Recorder(response_code="RC000004", response=None)
    client = _sync(rec)
    with pytest.raises(PayLinkError) as exc:
        client.get_invoice("INV-1")
    assert exc.value.response_code == "RC000004"


def test_http_error_raises():
    def handler(request):
        return httpx.Response(500, json={})

    client = PayLinkClient(CONFIG)
    client._client = httpx.Client(transport=httpx.MockTransport(handler))
    with pytest.raises(PayLinkError) as exc:
        client.cancel_invoice("INV-1")
    assert exc.value.status_code == 500


@pytest.mark.asyncio
async def test_async_create_invoice():
    rec = Recorder(
        response={
            "invid": "INV-A",
            "payment_link": "https://paylink.mn/p/INV-A",
            "status": "pending",
            "amount_total": 1,
            "currency": "MNT",
        }
    )
    client = _async(rec)
    invoice = await client.create_invoice(
        CreateInvoiceInput(
            amount_total=1,
            count_total=1,
            amount=1,
            description="d",
            merchant_ref="A",
        )
    )
    assert invoice.invid == "INV-A"
    await client.close()
