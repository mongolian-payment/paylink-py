"""Type definitions for the PayLink card payment SDK.

PayLink exposes a single endpoint (``POST /external/process``); the operation
is selected by the ``pc`` (process code) request header. Every call returns
HTTP 200 with a ``response_code`` field — ``RC000000`` means success.
"""

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Union

# A request signer: takes the exact JSON body string, returns the signature.
SignFn = Callable[[str], str]


@dataclass
class PayLinkConfig:
    """Configuration for the PayLink clients.

    Attributes:
        base_url: API base URL. Production ``https://paylink.mn/api/v1`` or
            test ``https://pay-link.fiba.mn/api/v1``.
        username: Merchant username, sent as the ``X-USERNAME`` header.
        signature_key: Secret key for the built-in HMAC-SHA256 signer. Ignored
            if ``sign`` is provided. Keep this in an environment variable.
        sign: Custom request signer. When provided it is used verbatim and
            ``signature_key`` is ignored.

    Note:
        PayLink's exact signature scheme is not published. The built-in default
        is HMAC-SHA256 (hex) over the request body — pass ``sign`` if PayLink
        specifies something different.
    """

    base_url: str
    username: str
    signature_key: Optional[str] = None
    sign: Optional[SignFn] = None


@dataclass
class SortField:
    """A sort directive used by list / report operations."""

    field: str
    dir: str = "desc"


@dataclass
class CreateInvoiceInput:
    """Input for creating an invoice (cu0900).

    Attributes:
        amount_total: Total invoice amount.
        count_total: Total item count.
        amount: Charged amount.
        description: Transaction description (``txndesc``).
        merchant_ref: Merchant reference / order number.
        fee_percent: Fee percentage (optional).
        fee_amount: Fee amount (optional).
        base_amount: Base amount before fee (optional).
    """

    amount_total: float
    count_total: int
    amount: float
    description: str
    merchant_ref: str
    fee_percent: Optional[float] = None
    fee_amount: Optional[float] = None
    base_amount: Optional[float] = None


@dataclass
class CreatedInvoice:
    """A created invoice (cu0900 response)."""

    invid: str
    payment_link: str
    status: str
    amount_total: float
    currency: str


@dataclass
class ListInvoicesInput:
    """Filter for listing invoices (cu0901) and the invoice report (cu0907)."""

    id: Optional[Union[str, int]] = None
    merchant_ref: Optional[str] = None
    status: Optional[str] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    skip: int = 0
    take: int = 20
    sort: Optional[List[SortField]] = None


@dataclass
class TransactionReportInput:
    """Filter for the transaction report (cu0909)."""

    invoice_id: Optional[Union[str, int]] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    status_id: Optional[int] = None
    skip: int = 0
    take: int = 20
    sort: Optional[List[SortField]] = None


# Response payloads are returned as plain dictionaries / lists exactly as the
# API sends them (snake_case keys). See the README for documented field names.
InvoiceListItem = Dict[str, Any]
InvoiceDetail = Dict[str, Any]
BatchMarkPaidResult = Dict[str, Any]
ReportResult = Dict[str, Any]
InvoiceSummary = Dict[str, Any]
TransactionSummary = Dict[str, Any]
