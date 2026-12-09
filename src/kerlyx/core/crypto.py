from __future__ import annotations

import base64
import binascii
from pathlib import Path

from kerlyx.core.models import PeerConfig


class KeyValidationError(ValueError):
    """Raised when a WireGuard key, key file, or peer key configuration is invalid."""


def is_valid_wireguard_key(key: str) -> bool:
    """Return True if key is a valid 32-byte base64-encoded WireGuard key."""
    cleaned = key.strip()
    if len(cleaned) != 44 or not cleaned.endswith("="):
        return False
    try:
        decoded = base64.b64decode(cleaned, validate=True)
    except (binascii.Error, ValueError):
        return False
    return len(decoded) == 32


def validate_wireguard_key(key: str, label: str = "WireGuard key") -> str:
    """Validate and return a normalized 32-byte base64 WireGuard key."""
    cleaned = key.strip()
    if not is_valid_wireguard_key(cleaned):
        raise KeyValidationError(
            f"Invalid {label}: expected a 44-character base64 string encoding 32 bytes."
        )
    return cleaned


def load_key_from_file(key_path: Path, label: str = "key file") -> str:
    """Read and validate a WireGuard key from a local file path."""
    if not key_path.exists():
        raise KeyValidationError(f"{label} does not exist at '{key_path}'.")
    if not key_path.is_file():
        raise KeyValidationError(f"{label} is not a regular file at '{key_path}'.")
    try:
        raw_bytes = key_path.read_bytes()
    except OSError as exc:
        raise KeyValidationError(f"Unable to read {label} at '{key_path}': {exc}") from exc

    for encoding in ("utf-8-sig", "utf-16", "latin-1"):
        try:
            text = raw_bytes.decode(encoding).strip()
            break
        except UnicodeDecodeError:
            continue
    else:
        raise KeyValidationError(f"Unable to decode {label} at '{key_path}'.")

    return validate_wireguard_key(text, label=label)

def validate_peer_keys(profile: PeerConfig) -> tuple[str, str]:
    """Validate peer public key and local private key file for a live WireGuard tunnel."""
    peer_public_key = validate_wireguard_key(profile.public_key, label="peer public_key")

    if not profile.private_key_path.strip():
        raise KeyValidationError(
            f"Profile '{profile.name}' requires 'private_key_path' for a live WireGuard tunnel."
        )

    private_key = load_key_from_file(
        Path(profile.private_key_path).expanduser(),
        label="client private key file",
    )
    return private_key, peer_public_key