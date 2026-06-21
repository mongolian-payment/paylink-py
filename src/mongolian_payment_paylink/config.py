"""Environment-based configuration loader for the PayLink SDK."""

import os

from .types import PayLinkConfig


def load_config_from_env() -> PayLinkConfig:
    """Load PayLink configuration from environment variables.

    Required:
        PAYLINK_BASE_URL      - API base URL (production or test).
        PAYLINK_USERNAME      - Merchant username.

    Optional:
        PAYLINK_SIGNATURE_KEY - Secret key for the built-in HMAC-SHA256 signer.

    Secrets must come from the environment — never hard-code them.

    Returns:
        A populated :class:`PayLinkConfig`.

    Raises:
        ValueError: If a required variable is missing.
    """
    base_url = os.environ.get("PAYLINK_BASE_URL")
    username = os.environ.get("PAYLINK_USERNAME")
    signature_key = os.environ.get("PAYLINK_SIGNATURE_KEY")

    if not base_url:
        raise ValueError("Missing environment variable: PAYLINK_BASE_URL")
    if not username:
        raise ValueError("Missing environment variable: PAYLINK_USERNAME")

    return PayLinkConfig(
        base_url=base_url, username=username, signature_key=signature_key
    )
