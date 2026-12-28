"""Security, password hashing, AES-256-GCM encryption, ID masking & image sanitization."""

from __future__ import annotations

import base64
import hashlib
import hmac
import io
import os
import re
import secrets
import time
from collections import defaultdict, deque
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from PIL import Image, ImageOps

from app.config import KEY_FILE_PATH, MAX_ID_PHOTO_BYTES

# ---------------------------------------------------------------------------
# Master Key Management (AES-256-GCM + derived HMAC blind-index subkey)
# ---------------------------------------------------------------------------

def _decode_key(raw: str) -> bytes:
    cleaned = raw.strip()
    # Accept 64-char hex or base64/base64url encoded 32 bytes
    if re.fullmatch(r"[0-9a-fA-F]{64}", cleaned):
        return bytes.fromhex(cleaned)
    padded = cleaned + "=" * (-len(cleaned) % 4)
    try:
        decoded = base64.urlsafe_b64decode(padded.encode("ascii"))
        if len(decoded) == 32:
            return decoded
    except Exception:
        pass
    raise ValueError(
        "SPARKSCREW_ENC_KEY must be a 32-byte key encoded as 64 hex chars or base64url."
    )


def load_or_create_master_key(key_file: Path = KEY_FILE_PATH) -> bytes:
    env_key = os.environ.get("SPARKSCREW_ENC_KEY")
    if env_key:
        return _decode_key(env_key)

    key_file.parent.mkdir(parents=True, exist_ok=True)
    if key_file.exists():
        content = key_file.read_text(encoding="utf-8").strip()
        return _decode_key(content)

    key = os.urandom(32)
    encoded = base64.urlsafe_b64encode(key).decode("ascii")
    key_file.write_text(encoded, encoding="utf-8")
    try:
        os.chmod(key_file, 0o600)
    except OSError:
        # Windows ACLs handle user-scoped permissions differently.
        pass
    return key


class FieldCipher:
    """AES-256-GCM authenticated encryption with domain-separated AAD & blind index key."""

    VERSION_BYTE = b"\x01"
    NONCE_LEN = 12

    def __init__(self, master_key: bytes):
        if len(master_key) != 32:
            raise ValueError("Master key must be exactly 32 bytes for AES-256-GCM.")
        # Domain-separated subkeys using HMAC-SHA256
        self._enc_key = hmac.new(master_key, b"sparkscrew:aes-256-gcm:v1", hashlib.sha256).digest()
        self._blind_key = hmac.new(master_key, b"sparkscrew:blind-index:v1", hashlib.sha256).digest()
        self._aesgcm = AESGCM(self._enc_key)

    def encrypt_bytes(self, plaintext: bytes, aad: str) -> bytes:
        nonce = os.urandom(self.NONCE_LEN)
        ct = self._aesgcm.encrypt(nonce, plaintext, aad.encode("utf-8"))
        return self.VERSION_BYTE + nonce + ct

    def decrypt_bytes(self, blob: bytes, aad: str) -> bytes:
        if not blob or blob[:1] != self.VERSION_BYTE or len(blob) < 1 + self.NONCE_LEN + 16:
            raise ValueError("Encrypted payload is malformed.")
        nonce = blob[1 : 1 + self.NONCE_LEN]
        ct = blob[1 + self.NONCE_LEN :]
        try:
            return self._aesgcm.decrypt(nonce, ct, aad.encode("utf-8"))
        except InvalidTag as exc:
            raise ValueError("Encrypted payload failed integrity verification.") from exc

    def encrypt_text(self, value: str | None, aad: str) -> str | None:
        if value is None or value == "":
            return None
        sealed = self.encrypt_bytes(value.encode("utf-8"), aad)
        return "enc:v1:" + base64.urlsafe_b64encode(sealed).decode("ascii")

    def decrypt_text(self, token: str | None, aad: str) -> str:
        if not token:
            return ""
        if not token.startswith("enc:v1:"):
            raise ValueError("Unexpected ciphertext format.")
        raw = base64.urlsafe_b64decode(token[7:].encode("ascii"))
        return self.decrypt_bytes(raw, aad).decode("utf-8")

    def blind_index(self, namespace: str, value: str) -> str:
        normalized = re.sub(r"\s+", "", value.strip().lower())
        msg = f"{namespace}:{normalized}".encode("utf-8")
        return hmac.new(self._blind_key, msg, hashlib.sha256).hexdigest()


# ---------------------------------------------------------------------------
# Password Hashing (scrypt memory-hard KDF)
# ---------------------------------------------------------------------------

SCRYPT_N = 16384
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_DKLEN = 32


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=SCRYPT_DKLEN,
    )
    salt_b64 = base64.urlsafe_b64encode(salt).decode("ascii")
    dk_b64 = base64.urlsafe_b64encode(dk).decode("ascii")
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt_b64}${dk_b64}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, n_s, r_s, p_s, salt_b64, dk_b64 = stored_hash.split("$")
        if scheme != "scrypt":
            return False
        salt = base64.urlsafe_b64decode(salt_b64.encode("ascii"))
        expected = base64.urlsafe_b64decode(dk_b64.encode("ascii"))
        derived = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=int(n_s),
            r=int(r_s),
            p=int(p_s),
            dklen=len(expected),
        )
        return hmac.compare_digest(derived, expected)
    except Exception:
        return False


def generate_session_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_csrf_token() -> str:
    return secrets.token_urlsafe(24)


# ---------------------------------------------------------------------------
# DPDP-Safe ID Masking & Phone Normalization
# ---------------------------------------------------------------------------

def normalize_phone(raw: str) -> str:
    digits = re.sub(r"\D+", "", raw or "")
    if digits.startswith("91") and len(digits) == 12:
        digits = digits[2:]
    if digits.startswith("0") and len(digits) == 11:
        digits = digits[1:]
    if not re.fullmatch(r"[6-9]\d{9}", digits):
        raise ValueError("Please enter a valid 10-digit Indian mobile number.")
    return "+91 " + digits[:5] + " " + digits[5:]


def phone_digits_only(normalized: str) -> str:
    return re.sub(r"\D+", "", normalized)


def mask_and_validate_id(id_type: str, raw_value: str) -> tuple[str, str, bool]:
    """
    Returns (masked_display, hash_input_for_dedupe, was_auto_masked).

    For Aadhaar: NEVER returns or stores the first 8 digits.
    Accepts either last 4 digits (recommended) OR full 12 digits (immediately masked).
    """
    cleaned = re.sub(r"[\s\-]+", "", (raw_value or "").strip().upper())
    if not cleaned:
        raise ValueError("Please enter your ID last 4 digits or reference number.")

    if id_type == "masked_aadhaar":
        # Strip leading X's if user typed XXXX XXXX 1234
        without_x = cleaned.replace("X", "")
        if re.fullmatch(r"\d{4}", without_x):
            return f"XXXX XXXX {without_x}", f"aadhaar-last4:{without_x}", False
        if re.fullmatch(r"\d{12}", cleaned):
            last4 = cleaned[-4:]
            # Full 12 digits are NEVER persisted — only masked display & salted HMAC blind index.
            return f"XXXX XXXX {last4}", f"aadhaar-full:{cleaned}", True
        raise ValueError(
            "For Aadhaar, enter only the last 4 digits (recommended) or a 12-digit number (auto-masked immediately)."
        )

    if len(cleaned) < 4 or len(cleaned) > 32:
        raise ValueError("ID reference must be between 4 and 32 characters.")
    if not re.fullmatch(r"[A-Z0-9/\-]+", cleaned):
        raise ValueError("ID reference may only contain letters, numbers, '/', and '-'.")

    # Mask all characters except the last 4 for privacy
    visible = cleaned[-4:]
    masked_len = max(4, len(cleaned) - 4)
    if id_type in {"college_id", "digilocker_ref"} and len(cleaned) <= 8:
        masked_display = ("•" * (len(cleaned) - 4)) + visible if len(cleaned) > 4 else visible
    else:
        masked_display = ("X" * min(masked_len, 8)) + " " + visible
    return masked_display, f"{id_type}:{cleaned}", len(cleaned) > 4


# ---------------------------------------------------------------------------
# Verification Image Sanitization (strips EXIF/GPS & validates real image)
# ---------------------------------------------------------------------------

ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}


def sanitize_id_image(raw_bytes: bytes) -> bytes:
    if not raw_bytes:
        raise ValueError("Uploaded file is empty.")
    if len(raw_bytes) > MAX_ID_PHOTO_BYTES:
        raise ValueError("ID photo must be 2 MB or smaller.")

    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            fmt = (img.format or "").upper()
            if fmt not in ALLOWED_IMAGE_FORMATS:
                raise ValueError("Only JPG, PNG, or WebP images are allowed.")
            img = ImageOps.exif_transpose(img)
            # Re-create clean pixel buffer to guarantee ALL EXIF/GPS/metadata is stripped.
            if img.mode in ("RGBA", "LA", "P"):
                bg = Image.new("RGB", img.size, (255, 255, 255))
                converted = img.convert("RGBA")
                bg.paste(converted, mask=converted.split()[-1])
                clean = bg
            else:
                clean = img.convert("RGB")
            clean.thumbnail((1400, 1400))
            out = io.BytesIO()
            clean.save(out, format="JPEG", quality=82, optimize=True)
            return out.getvalue()
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("Uploaded file is not a valid image.") from exc


# ---------------------------------------------------------------------------
# Lightweight Sliding-Window Rate Limiter
# ---------------------------------------------------------------------------

class RateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str, max_requests: int, window_seconds: int) -> bool:
        now = time.monotonic()
        bucket = self._hits[key]
        cutoff = now - window_seconds
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) >= max_requests:
            return False
        bucket.append(now)
        return True

    def reset(self) -> None:
        self._hits.clear()
