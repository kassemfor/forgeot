"""Edge Agent security: HMAC config/command verification & mTLS certificate management."""

from __future__ import annotations

import hashlib
import hmac
import json
from pathlib import Path
from typing import Any


def verify_hmac_signature(payload: dict[str, Any], signature: str, signing_secret: str) -> bool:
    if not signature or not signing_secret:
        return False
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    expected = hmac.new(signing_secret.encode("utf-8"), canonical, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def save_mtls_bundle(cert_dir: str, ca_pem: str, cert_pem: str, key_pem: str) -> dict[str, str]:
    root = Path(cert_dir)
    root.mkdir(parents=True, exist_ok=True)
    ca_path = root / "ca.crt"
    cert_path = root / "agent.crt"
    key_path = root / "agent.key"
    ca_path.write_text(ca_pem, encoding="utf-8")
    cert_path.write_text(cert_pem, encoding="utf-8")
    key_path.write_text(key_pem, encoding="utf-8")
    try:
        key_path.chmod(0o600)
    except OSError:
        pass
    return {"ca_cert": str(ca_path), "client_cert": str(cert_path), "client_key": str(key_path)}
