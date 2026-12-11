"""Security utilities: password hashing, JWT tokens, Fernet encryption, redaction, and Edge CA/signing."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import jwt
from cryptography import x509
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

from .config import get_settings

PBKDF2_ITERATIONS = 310_000

_SECRET_PATTERNS = [
    re.compile(r"(sk-[A-Za-z0-9\-_]{16,})"),
    re.compile(r"(gh[pousr]_[A-Za-z0-9_]{16,})"),
    re.compile(r"(github_pat_[A-Za-z0-9_]{20,})"),
    re.compile(r"(Bearer\s+[A-Za-z0-9\-._~+/]+=*)", re.IGNORECASE),
    re.compile(r"(-----BEGIN [A-Z ]+PRIVATE KEY-----[\s\S]+?-----END [A-Z ]+PRIVATE KEY-----)"),
    re.compile(r"((?:password|secret|api_key|token)\s*[:=]\s*['\"]?)([^\s'\",;]+)", re.IGNORECASE),
]


def hash_password(password: str) -> str:
    """Hash a password using PBKDF2-HMAC-SHA256 with a 16-byte random salt."""
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2 hash in constant time."""
    try:
        algo, iter_str, salt_b64, dk_b64 = stored_hash.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(dk_b64)
        candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
        return hmac.compare_digest(candidate, expected)
    except Exception:
        return False


def _get_fernet() -> Fernet:
    raw = get_settings().encryption_key.encode("utf-8")
    try:
        return Fernet(raw)
    except Exception:
        digest = hashlib.sha256(raw).digest()
        return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_secret(plaintext: str) -> str:
    """Encrypt sensitive credentials (GitHub PATs, AI API keys) at rest."""
    return _get_fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str) -> str:
    """Decrypt a stored secret; returns empty string if invalid."""
    try:
        return _get_fernet().decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except (InvalidToken, Exception):
        return ""


def redact_secrets(text: str) -> str:
    """Redact tokens, API keys, passwords, and private keys before logging or AI dispatch."""
    if not text:
        return text
    out = text
    for idx, pat in enumerate(_SECRET_PATTERNS):
        if idx == 5:
            out = pat.sub(r"\1[REDACTED]", out)
        else:
            out = pat.sub("[REDACTED]", out)
    return out


def create_access_token(
    subject: str,
    email: str,
    is_platform_admin: bool = False,
    token_type: str = "access",
    expires_delta: timedelta | None = None,
) -> tuple[str, str, datetime]:
    """Create a signed JWT token and return (token, jti, expires_at)."""
    settings = get_settings()
    now = datetime.now(UTC)
    exp = now + (expires_delta or timedelta(minutes=settings.access_token_minutes))
    jti = str(uuid.uuid4())
    payload: dict[str, Any] = {
        "sub": subject,
        "email": email,
        "platform_admin": is_platform_admin,
        "type": token_type,
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    return token, jti, exp


def decode_token(token: str) -> dict[str, Any]:
    """Decode and validate a JWT token."""
    settings = get_settings()
    return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])


def sign_edge_payload(payload: dict[str, Any]) -> str:
    """Sign an edge configuration or command bundle with HMAC-SHA256."""
    secret = get_settings().edge_signing_secret.encode("utf-8")
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hmac.new(secret, canonical, hashlib.sha256).hexdigest()


def verify_edge_signature(payload: dict[str, Any], signature: str) -> bool:
    """Verify HMAC-SHA256 signature on an edge configuration bundle."""
    expected = sign_edge_payload(payload)
    return hmac.compare_digest(expected, signature)


class EdgeCertificateAuthority:
    """Internal X.509 CA for issuing and verifying Edge Agent mTLS client certificates."""

    def __init__(self, certs_dir: str | None = None) -> None:
        root = Path(certs_dir or get_settings().certs_root)
        root.mkdir(parents=True, exist_ok=True)
        self.ca_key_path = root / "forgeot_ca.key"
        self.ca_cert_path = root / "forgeot_ca.crt"
        self._ensure_ca()

    def _ensure_ca(self) -> None:
        if self.ca_key_path.exists() and self.ca_cert_path.exists():
            return
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        subject = issuer = x509.Name(
            [
                x509.NameAttribute(NameOID.ORGANIZATION_NAME, "ForgeOT OT Security CA"),
                x509.NameAttribute(NameOID.COMMON_NAME, "ForgeOT Internal Root CA"),
            ]
        )
        now = datetime.now(UTC)
        cert = (
            x509.CertificateBuilder()
            .subject_name(subject)
            .issuer_name(issuer)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=5))
            .not_valid_after(now + timedelta(days=3650))
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
            .sign(key, hashes.SHA256())
        )
        self.ca_key_path.write_bytes(
            key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        )
        self.ca_cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))

    def ca_cert_pem(self) -> str:
        return self.ca_cert_path.read_text(encoding="utf-8")

    def issue_agent_certificate(self, agent_id: str, org_id: str) -> dict[str, str]:
        """Issue an X.509 client certificate and private key for an enrolled Edge Agent."""
        ca_key = serialization.load_pem_private_key(self.ca_key_path.read_bytes(), password=None)
        ca_cert = x509.load_pem_x509_certificate(self.ca_cert_path.read_bytes())

        agent_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        subject = x509.Name(
            [
                x509.NameAttribute(NameOID.ORGANIZATION_NAME, f"ForgeOT-Org-{org_id}"),
                x509.NameAttribute(NameOID.COMMON_NAME, f"edge-agent-{agent_id}"),
            ]
        )
        now = datetime.now(UTC)
        serial = x509.random_serial_number()
        cert = (
            x509.CertificateBuilder()
            .subject_name(subject)
            .issuer_name(ca_cert.subject)
            .public_key(agent_key.public_key())
            .serial_number(serial)
            .not_valid_before(now - timedelta(minutes=5))
            .not_valid_after(now + timedelta(days=365))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .sign(ca_key, hashes.SHA256())  # type: ignore[arg-type]
        )
        cert_pem = cert.public_bytes(serialization.Encoding.PEM).decode("utf-8")
        key_pem = agent_key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ).decode("utf-8")
        fingerprint = cert.fingerprint(hashes.SHA256()).hex()
        return {
            "serial_number": hex(serial),
            "fingerprint_sha256": fingerprint,
            "certificate_pem": cert_pem,
            "private_key_pem": key_pem,
            "ca_cert_pem": self.ca_cert_pem(),
        }
