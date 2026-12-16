"""
Security utilities for FloodRescue:
  - Secret & environment configuration
  - PBKDF2-HMAC-SHA256 password hashing
  - Authenticated field-level encryption (IV + CTR + HMAC-SHA256)
  - HS256 signed session tokens with DB revocation & CSRF tokens
  - Role-based access control (admin, operator, viewer)
  - XSS text sanitization & HMAC webhook verification
"""
import base64
import datetime as dt
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import uuid
from typing import Optional

from fastapi import Cookie, Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session

from .db import get_db
from .models import User, UserSession

logger = logging.getLogger(__name__)

_DEFAULT_DEV_SECRET = "floodrescue-dev-secret-change-in-production"
SECRET_KEY = os.getenv("SECRET_KEY", _DEFAULT_DEV_SECRET)
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "floodrescue-webhook-secret-change-me")
PAYMENT_WEBHOOK_SECRET = os.getenv("PAYMENT_WEBHOOK_SECRET", "floodrescue-payment-secret-change-me")
DATA_ENCRYPTION_KEY = os.getenv("DATA_ENCRYPTION_KEY", SECRET_KEY)
TOKEN_TTL_HOURS = int(os.getenv("TOKEN_TTL_HOURS", "12"))

if SECRET_KEY == _DEFAULT_DEV_SECRET:
    logger.warning("Using default development SECRET_KEY; set SECRET_KEY env var in production.")


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + pad)


# --- Password Hashing (#16) ---

def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 200_000)
    return f"pbkdf2_sha256$200000${_b64url_encode(salt)}${_b64url_encode(dk)}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        alg, iters_s, salt_b64, dk_b64 = stored_hash.split("$", 3)
        if alg != "pbkdf2_sha256":
            return False
        iters = int(iters_s)
        salt = _b64url_decode(salt_b64)
        expected = _b64url_decode(dk_b64)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iters)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


# --- Field-Level Data Encryption (#14) ---

def _derive_enc_mac_keys() -> tuple[bytes, bytes]:
    master = hashlib.sha256(DATA_ENCRYPTION_KEY.encode("utf-8")).digest()
    enc_key = hmac.new(master, b"enc", hashlib.sha256).digest()
    mac_key = hmac.new(master, b"mac", hashlib.sha256).digest()
    return enc_key, mac_key


def encrypt_field(plaintext: Optional[str]) -> Optional[str]:
    if plaintext is None:
        return None
    enc_key, mac_key = _derive_enc_mac_keys()
    iv = secrets.token_bytes(16)
    pt_bytes = plaintext.encode("utf-8")
    stream = bytearray()
    counter = 0
    while len(stream) < len(pt_bytes):
        block = hashlib.sha256(enc_key + iv + counter.to_bytes(4, "big")).digest()
        stream.extend(block)
        counter += 1
    ct = bytes(a ^ b for a, b in zip(pt_bytes, stream))
    tag = hmac.new(mac_key, iv + ct, hashlib.sha256).digest()
    return f"v1.{_b64url_encode(iv)}.{_b64url_encode(ct)}.{_b64url_encode(tag)}"


def decrypt_field(ciphertext: Optional[str]) -> Optional[str]:
    if ciphertext is None:
        return None
    try:
        ver, iv_s, ct_s, tag_s = ciphertext.split(".", 3)
        if ver != "v1":
            raise ValueError("Unsupported version")
        iv = _b64url_decode(iv_s)
        ct = _b64url_decode(ct_s)
        tag = _b64url_decode(tag_s)
        enc_key, mac_key = _derive_enc_mac_keys()
        expected_tag = hmac.new(mac_key, iv + ct, hashlib.sha256).digest()
        if not hmac.compare_digest(tag, expected_tag):
            raise ValueError("MAC verification failed")
        stream = bytearray()
        counter = 0
        while len(stream) < len(ct):
            block = hashlib.sha256(enc_key + iv + counter.to_bytes(4, "big")).digest()
            stream.extend(block)
            counter += 1
        pt = bytes(a ^ b for a, b in zip(ct, stream))
        return pt.decode("utf-8")
    except Exception as exc:
        raise ValueError("Decryption failed") from exc


# --- Signed Session Tokens (#1, #15) ---

def create_access_token(user_id: str, role: str, jti: str, expires_utc: dt.datetime) -> str:
    header = _b64url_encode(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    payload = _b64url_encode(
        json.dumps(
            {
                "sub": user_id,
                "role": role,
                "jti": jti,
                "exp": int(expires_utc.timestamp()),
            },
            separators=(",", ":"),
        ).encode()
    )
    signing_input = f"{header}.{payload}".encode("ascii")
    sig = hmac.new(SECRET_KEY.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{header}.{payload}.{_b64url_encode(sig)}"


def decode_access_token(token: str) -> dict:
    try:
        header_b64, payload_b64, sig_b64 = token.split(".", 2)
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        expected_sig = hmac.new(SECRET_KEY.encode("utf-8"), signing_input, hashlib.sha256).digest()
        if not hmac.compare_digest(_b64url_decode(sig_b64), expected_sig):
            raise ValueError("Invalid token signature")
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(dt.datetime.now(dt.timezone.utc).timestamp()):
            raise ValueError("Token expired")
        return payload
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
        ) from exc


# --- XSS Sanitization (#7) ---

_HTML_TAG_RE = re.compile(r"<[^>]*?>")


def sanitize_text(value: Optional[str], max_len: int = 500) -> Optional[str]:
    if value is None:
        return None
    cleaned = _HTML_TAG_RE.sub("", value)
    cleaned = "".join(ch for ch in cleaned if ch >= " " or ch in "\n\t")
    return cleaned.strip()[:max_len]


# --- HMAC Webhook Verification (#18, #19) ---

def verify_hmac_signature(payload_bytes: bytes, signature_header: Optional[str], secret: str) -> bool:
    if not signature_header:
        return False
    sig = signature_header.strip()
    if sig.startswith("sha256="):
        sig = sig[7:]
    expected = hmac.new(secret.encode("utf-8"), payload_bytes, hashlib.sha256).hexdigest()
    return hmac.compare_digest(sig.lower(), expected.lower())


# --- FastAPI Auth & RBAC Dependencies (#1, #2, #3, #8) ---

def get_current_user(
    request: Request,
    authorization: Optional[str] = Header(default=None),
    session_cookie: Optional[str] = Cookie(default=None, alias="fr_session"),
    x_csrf_token: Optional[str] = Header(default=None, alias="X-CSRF-Token"),
    db: Session = Depends(get_db),
) -> User:
    token = None
    used_cookie = False
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
    elif session_cookie:
        token = session_cookie
        used_cookie = True

    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")

    payload = decode_access_token(token)
    jti = payload.get("jti")
    sess = db.query(UserSession).filter(UserSession.token_jti == jti).first()
    if not sess or sess.revoked:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session revoked or not found")

    exp = sess.expires_utc
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=dt.timezone.utc)
    if exp < dt.datetime.now(dt.timezone.utc):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired")

    # CSRF check (#8) for cookie-authenticated mutating requests
    if used_cookie and request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        if not x_csrf_token or not hmac.compare_digest(x_csrf_token, sess.csrf_token):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid or missing CSRF token")

    user = db.query(User).filter(User.id == payload.get("sub"), User.is_active == True).first()  # noqa: E712
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User inactive or not found")

    request.state.session_jti = jti
    request.state.user_id = str(user.id)
    return user


def require_role(*allowed_roles: str):
    def _dep(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Requires role in {list(allowed_roles)}",
            )
        return user

    return _dep


def ensure_default_demo_user(db: Session):
    """Create a demo operator/admin user in dev if none exist so the console works out of the box."""
    demo_email = os.getenv("DEMO_ADMIN_EMAIL", "operator@floodrescue.local")
    demo_pw = os.getenv("DEMO_ADMIN_PASSWORD", "FloodRescue!2026")
    existing = db.query(User).filter(User.email == demo_email).first()
    if not existing:
        db.add(
            User(
                id=str(uuid.uuid4()),
                email=demo_email,
                password_hash=hash_password(demo_pw),
                role="admin",
                encrypted_contact=encrypt_field("+91-000-000-0000"),
                is_active=True,
            )
        )
        db.commit()
