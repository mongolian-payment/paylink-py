"""Custom error class and response codes for the PayLink SDK."""

from typing import Any, Optional

#: The PayLink response code that indicates success.
SUCCESS_CODE = "RC000000"

#: Known PayLink response codes and their meanings.
RESPONSE_CODE_MESSAGES = {
    "RC000000": "Success",
    "RC000001": "Invalid process code",
    "RC000002": "Process code not allowed",
    "RC000003": "System error",
    "RC000004": "Authentication failed",
    "RC000005": "Invalid username",
    "RC000006": "Invalid signature",
    "RC000015": "Record not found",
    "RC000027": "Record not found",
    "RC000028": "Record not found",
    "VC000008": "Missing required field",
    "VC000012": "Invalid pagination",
}


def describe_response_code(code: str) -> str:
    """Return a human-readable message for a PayLink response code."""
    return RESPONSE_CODE_MESSAGES.get(code, f"PayLink error {code}")


class PayLinkError(Exception):
    """Error raised by the PayLink SDK.

    Attributes:
        response_code: PayLink response code (e.g. ``RC000004``), if any.
        status_code: HTTP status code, if the failure was at transport level.
        response: Raw response body, if available.
    """

    def __init__(
        self,
        message: str,
        response_code: Optional[str] = None,
        status_code: Optional[int] = None,
        response: Optional[Any] = None,
    ) -> None:
        super().__init__(message)
        self.response_code = response_code
        self.status_code = status_code
        self.response = response
