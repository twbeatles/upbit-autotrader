"""
Settings store with schema migration and DPAPI credential handling.
"""

import json
import os
from typing import Any, Dict, Optional

from upbit_autotrader.services.security import DPAPIError, decrypt_dpapi, encrypt_dpapi

SETTINGS_VERSION = 2


def load_settings(path: str) -> Dict[str, Any]:
    """Load settings and normalize API credential fields."""
    if not os.path.exists(path):
        return {}

    with open(path, "r", encoding="utf-8") as fp:
        data = json.load(fp)

    normalized = dict(data)
    normalized["_credential_error"] = data.get("_credential_error")

    # ISSUE-013: Discord 웹훅도 DPAPI 암호화 대상이다. 구버전 평문 키와 호환된다.
    raw_webhook = data.get("discord_webhook", "")
    if isinstance(raw_webhook, dict) and raw_webhook.get("storage") == "dpapi":
        webhook_enc = str(raw_webhook.get("webhook_enc", "") or "")
        try:
            normalized["discord_webhook"] = decrypt_dpapi(webhook_enc) if webhook_enc else ""
        except DPAPIError as exc:
            normalized["discord_webhook"] = ""
            normalized["_credential_error"] = str(exc)
    else:
        normalized["discord_webhook"] = str(raw_webhook or "")

    api_credentials = data.get("api_credentials", {})
    if isinstance(api_credentials, dict) and api_credentials.get("storage") == "dpapi":
        access_enc = api_credentials.get("access_enc", "")
        secret_enc = api_credentials.get("secret_enc", "")
        try:
            normalized["access_key"] = decrypt_dpapi(access_enc) if access_enc else ""
            normalized["secret_key"] = decrypt_dpapi(secret_enc) if secret_enc else ""
        except DPAPIError as exc:
            normalized["access_key"] = ""
            normalized["secret_key"] = ""
            normalized["_credential_error"] = str(exc)
    else:
        # Legacy plain-text schema
        normalized["access_key"] = data.get("access_key", "")
        normalized["secret_key"] = data.get("secret_key", "")

    return normalized


def save_settings(path: str, settings: Dict[str, Any]) -> Optional[str]:
    """Save settings in v2 schema with DPAPI-protected credentials.

    Returns a credential-error message when API keys could not be encrypted
    (e.g. on a non-Windows platform): all other settings are still persisted
    and the keys are stored empty rather than failing the whole save.
    Returns None when keys were stored (or were empty).
    """
    from upbit_autotrader.services.atomic_file import write_json_atomic

    payload = dict(settings)

    access_key = str(payload.pop("access_key", "") or "").strip()
    secret_key = str(payload.pop("secret_key", "") or "").strip()
    webhook = str(payload.pop("discord_webhook", "") or "").strip()
    payload.pop("_credential_error", None)

    credential_error: Optional[str] = None
    access_enc, secret_enc, webhook_enc = "", "", ""
    try:
        access_enc = encrypt_dpapi(access_key) if access_key else ""
        secret_enc = encrypt_dpapi(secret_key) if secret_key else ""
        # ISSUE-013: 웹훅 평문을 저장하지 않는다. 비어 있으면 마커만 둔다.
        webhook_enc = encrypt_dpapi(webhook) if webhook else ""
    except DPAPIError as exc:
        credential_error = str(exc)

    if webhook:
        payload["discord_webhook"] = {"storage": "dpapi", "webhook_enc": webhook_enc}
    else:
        payload["discord_webhook"] = ""

    payload["settings_version"] = SETTINGS_VERSION
    payload["api_credentials"] = {
        "storage": "dpapi",
        "access_enc": access_enc,
        "secret_enc": secret_enc,
    }
    if credential_error is not None:
        payload["_credential_error"] = credential_error

    # Legacy plain-text credentials are migration-only; never persist in v2.
    payload.pop("access_key", None)
    payload.pop("secret_key", None)

    write_json_atomic(path, payload)
    return credential_error


