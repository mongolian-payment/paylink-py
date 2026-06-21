"""PayLink card payment API clients (sync and async).

Both :class:`PayLinkClient` and :class:`AsyncPayLinkClient` wrap PayLink's
single ``POST /external/process`` endpoint; each method sets the appropriate
``pc`` (process code) header. Successful calls return the ``response`` payload;
non-success ``response_code`` values raise :class:`PayLinkError`.
"""

import hashlib
import hmac
import json
import re
from typing import Any, Dict, List, Optional

import httpx

from .errors import PayLinkError, SUCCESS_CODE, describe_response_code
from .types import (
    CreatedInvoice,
    CreateInvoiceInput,
    ListInvoicesInput,
    PayLinkConfig,
    SignFn,
    SortField,
    TransactionReportInput,
)

_PROCESS_PATH = "/external/process"


def _make_signer(config: PayLinkConfig) -> SignFn:
    """Resolve the request signer from config (custom or default HMAC)."""
    if config.sign is not None:
        return config.sign
    if config.signature_key:
        key = config.signature_key.encode("utf-8")

        def _sign(body: str) -> str:
            # Default signer. NOTE: PayLink's exact scheme is not published;
            # this assumes HMAC-SHA256 (hex) over the request body. Pass a
            # custom ``sign`` if PayLink specifies otherwise.
            return hmac.new(key, body.encode("utf-8"), hashlib.sha256).hexdigest()

        return _sign
    raise ValueError(
        "PayLinkClient: provide either `signature_key` (for the default HMAC "
        "signer) or a custom `sign` function"
    )


def _sort_to_wire(sort: Optional[List[SortField]]) -> Optional[List[Dict[str, str]]]:
    if sort is None:
        return None
    return [{"field": s.field, "dir": s.dir} for s in sort]


def _build_list_payload(input_: ListInvoicesInput) -> Dict[str, Any]:
    wire: Dict[str, Any] = {"skip": input_.skip, "take": input_.take}
    if input_.id is not None:
        wire["id"] = input_.id
    if input_.merchant_ref is not None:
        wire["merchant_ref"] = input_.merchant_ref
    if input_.status is not None:
        wire["status"] = input_.status
    if input_.date_from is not None:
        wire["date_from"] = input_.date_from
    if input_.date_to is not None:
        wire["date_to"] = input_.date_to
    sort = _sort_to_wire(input_.sort)
    if sort is not None:
        wire["sort"] = sort
    return wire


def _build_txn_payload(input_: TransactionReportInput) -> Dict[str, Any]:
    wire: Dict[str, Any] = {
        "skip": input_.skip,
        "take": input_.take,
        "statusid": input_.status_id,
    }
    if input_.invoice_id is not None:
        wire["invoice_id"] = input_.invoice_id
    if input_.date_from is not None:
        wire["date_from"] = input_.date_from
    if input_.date_to is not None:
        wire["date_to"] = input_.date_to
    sort = _sort_to_wire(input_.sort)
    if sort is not None:
        wire["sort"] = sort
    return wire


def _build_invoice_payload(input_: CreateInvoiceInput) -> Dict[str, Any]:
    wire: Dict[str, Any] = {
        "amount_total": input_.amount_total,
        "count_total": input_.count_total,
        "amount": input_.amount,
        "txndesc": input_.description,
        "merchant_ref": input_.merchant_ref,
    }
    if input_.fee_percent is not None:
        wire["fee_percent"] = input_.fee_percent
    if input_.fee_amount is not None:
        wire["fee_amount"] = input_.fee_amount
    if input_.base_amount is not None:
        wire["base_amount"] = input_.base_amount
    return wire


def _map_created_invoice(r: Dict[str, Any]) -> CreatedInvoice:
    return CreatedInvoice(
        invid=r["invid"],
        payment_link=r["payment_link"],
        status=r["status"],
        amount_total=r["amount_total"],
        currency=r["currency"],
    )


def _serialize(payload: Any) -> str:
    """Serialize the request body deterministically (compact, no spaces)."""
    return json.dumps(payload if payload is not None else {}, separators=(",", ":"))


def _interpret(res: httpx.Response, pc: str) -> Any:
    """Validate the response envelope and return its ``response`` payload."""
    parsed: Any = None
    if "application/json" in res.headers.get("content-type", ""):
        try:
            parsed = res.json()
        except ValueError:
            parsed = None

    if res.status_code >= 400:
        raise PayLinkError(
            f"PayLink HTTP error: {pc} ({res.status_code})",
            status_code=res.status_code,
            response=parsed,
        )

    if not isinstance(parsed, dict) or not isinstance(
        parsed.get("response_code"), str
    ):
        raise PayLinkError(
            f"PayLink: malformed response for {pc}",
            status_code=res.status_code,
            response=parsed,
        )

    code = parsed["response_code"]
    if code != SUCCESS_CODE:
        message = parsed.get("response_message") or describe_response_code(code)
        raise PayLinkError(
            f"PayLink {pc} failed: {code} - {message}",
            response_code=code,
            response=parsed,
        )

    return parsed.get("response")


class PayLinkClient:
    """Synchronous PayLink API client.

    Example::

        from mongolian_payment_paylink import PayLinkClient, PayLinkConfig

        client = PayLinkClient(PayLinkConfig(
            base_url="https://paylink.mn/api/v1",
            username="MERCHANT",
            signature_key="...",
        ))
        invoice = client.create_invoice(CreateInvoiceInput(
            amount_total=10000, count_total=1, amount=10000,
            description="Order #1", merchant_ref="ORDER-1",
        ))
    """

    def __init__(self, config: PayLinkConfig) -> None:
        if not config.base_url:
            raise ValueError("PayLinkClient: base_url is required")
        if not config.username:
            raise ValueError("PayLinkClient: username is required")
        self._base_url = re.sub(r"/+$", "", config.base_url)
        self._username = config.username
        self._sign = _make_signer(config)
        self._client = httpx.Client()

    def _process(self, pc: str, payload: Any) -> Any:
        body = _serialize(payload)
        res = self._client.post(
            f"{self._base_url}{_PROCESS_PATH}",
            content=body,
            headers={
                "pc": pc,
                "X-USERNAME": self._username,
                "X-SIGNATURE": self._sign(body),
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
        )
        return _interpret(res, pc)

    # -- Invoices -----------------------------------------------------------

    def create_invoice(self, input_: CreateInvoiceInput) -> CreatedInvoice:
        """Create an invoice (cu0900)."""
        return _map_created_invoice(
            self._process("cu0900", _build_invoice_payload(input_))
        )

    def list_invoices(
        self, input_: Optional[ListInvoicesInput] = None
    ) -> List[Dict[str, Any]]:
        """List invoices (cu0901)."""
        return self._process("cu0901", _build_list_payload(input_ or ListInvoicesInput()))

    def get_invoice(self, invid: str) -> Dict[str, Any]:
        """Get full invoice detail including transactions (cu0904)."""
        return self._process("cu0904", {"invid": invid})

    def cancel_invoice(self, invid: str) -> Any:
        """Cancel an invoice (cu0905)."""
        return self._process("cu0905", {"invid": invid})

    def batch_mark_paid(self, invid: str) -> Dict[str, Any]:
        """Batch mark an invoice as paid (cu0906)."""
        return self._process("cu0906", {"invid": invid})

    # -- Reports & summaries ------------------------------------------------

    def invoice_report(
        self, input_: Optional[ListInvoicesInput] = None
    ) -> Dict[str, Any]:
        """Invoice report (cu0907)."""
        return self._process("cu0907", _build_list_payload(input_ or ListInvoicesInput()))

    def invoice_summary(
        self, input_: Optional[ListInvoicesInput] = None
    ) -> Dict[str, Any]:
        """Invoice summary counters (cu0908)."""
        return self._process("cu0908", _build_list_payload(input_ or ListInvoicesInput()))

    def transaction_report(
        self, input_: Optional[TransactionReportInput] = None
    ) -> Dict[str, Any]:
        """Transaction report (cu0909)."""
        return self._process(
            "cu0909", _build_txn_payload(input_ or TransactionReportInput())
        )

    def transaction_summary(
        self, input_: Optional[TransactionReportInput] = None
    ) -> Dict[str, Any]:
        """Transaction summary counters (cu0910)."""
        return self._process(
            "cu0910", _build_txn_payload(input_ or TransactionReportInput())
        )

    # -- Lifecycle ----------------------------------------------------------

    def close(self) -> None:
        """Close the underlying HTTP client."""
        self._client.close()

    def __enter__(self) -> "PayLinkClient":
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()


class AsyncPayLinkClient:
    """Asynchronous PayLink API client.

    Mirrors :class:`PayLinkClient` with ``async`` methods.
    """

    def __init__(self, config: PayLinkConfig) -> None:
        if not config.base_url:
            raise ValueError("AsyncPayLinkClient: base_url is required")
        if not config.username:
            raise ValueError("AsyncPayLinkClient: username is required")
        self._base_url = re.sub(r"/+$", "", config.base_url)
        self._username = config.username
        self._sign = _make_signer(config)
        self._client = httpx.AsyncClient()

    async def _process(self, pc: str, payload: Any) -> Any:
        body = _serialize(payload)
        res = await self._client.post(
            f"{self._base_url}{_PROCESS_PATH}",
            content=body,
            headers={
                "pc": pc,
                "X-USERNAME": self._username,
                "X-SIGNATURE": self._sign(body),
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
        )
        return _interpret(res, pc)

    async def create_invoice(self, input_: CreateInvoiceInput) -> CreatedInvoice:
        """Create an invoice (cu0900)."""
        return _map_created_invoice(
            await self._process("cu0900", _build_invoice_payload(input_))
        )

    async def list_invoices(
        self, input_: Optional[ListInvoicesInput] = None
    ) -> List[Dict[str, Any]]:
        """List invoices (cu0901)."""
        return await self._process(
            "cu0901", _build_list_payload(input_ or ListInvoicesInput())
        )

    async def get_invoice(self, invid: str) -> Dict[str, Any]:
        """Get full invoice detail including transactions (cu0904)."""
        return await self._process("cu0904", {"invid": invid})

    async def cancel_invoice(self, invid: str) -> Any:
        """Cancel an invoice (cu0905)."""
        return await self._process("cu0905", {"invid": invid})

    async def batch_mark_paid(self, invid: str) -> Dict[str, Any]:
        """Batch mark an invoice as paid (cu0906)."""
        return await self._process("cu0906", {"invid": invid})

    async def invoice_report(
        self, input_: Optional[ListInvoicesInput] = None
    ) -> Dict[str, Any]:
        """Invoice report (cu0907)."""
        return await self._process(
            "cu0907", _build_list_payload(input_ or ListInvoicesInput())
        )

    async def invoice_summary(
        self, input_: Optional[ListInvoicesInput] = None
    ) -> Dict[str, Any]:
        """Invoice summary counters (cu0908)."""
        return await self._process(
            "cu0908", _build_list_payload(input_ or ListInvoicesInput())
        )

    async def transaction_report(
        self, input_: Optional[TransactionReportInput] = None
    ) -> Dict[str, Any]:
        """Transaction report (cu0909)."""
        return await self._process(
            "cu0909", _build_txn_payload(input_ or TransactionReportInput())
        )

    async def transaction_summary(
        self, input_: Optional[TransactionReportInput] = None
    ) -> Dict[str, Any]:
        """Transaction summary counters (cu0910)."""
        return await self._process(
            "cu0910", _build_txn_payload(input_ or TransactionReportInput())
        )

    async def close(self) -> None:
        """Close the underlying HTTP client."""
        await self._client.aclose()

    async def __aenter__(self) -> "AsyncPayLinkClient":
        return self

    async def __aexit__(self, *args: Any) -> None:
        await self.close()
