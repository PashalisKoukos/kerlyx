from __future__ import annotations

import json
import re
from pathlib import Path

from kerlyx.core.models import PeerConfig

_SAFE_NAME_PATTERN = re.compile(r"^[A-Za-z0-9._-]+$")


class ProfileStorageError(RuntimeError):
    """Raised when reading, writing, or validating a stored tunnel profile fails."""


class ProfileRepository:
    """Manages local JSON peer profiles outside the project source tree."""

    def __init__(self, storage_dir: Path | None = None) -> None:
        base_dir = storage_dir if storage_dir is not None else (Path.home() / ".kerlyx" / "profiles")
        self._storage_dir = base_dir
        self._storage_dir.mkdir(parents=True, exist_ok=True)

    @property
    def storage_dir(self) -> Path:
        return self._storage_dir

    def _profile_path(self, profile_name: str) -> Path:
        cleaned = profile_name.strip()
        if not cleaned or not _SAFE_NAME_PATTERN.match(cleaned):
            raise ProfileStorageError(
                f"Invalid profile name '{profile_name}'. Use only letters, numbers, '.', '_', or '-'."
            )
        return self._storage_dir / f"{cleaned}.json"

    def save(self, profile: PeerConfig) -> Path:
        """Persist a PeerConfig to disk as formatted JSON."""
        target = self._profile_path(profile.name)
        payload = {
            "name": profile.name,
            "interface_name": profile.interface_name,
            "endpoint": profile.endpoint,
            "allowed_ips": profile.allowed_ips,
            "client_address": profile.client_address,
            "dns": profile.dns,
            "public_key": profile.public_key,
            "private_key_path": profile.private_key_path,
            "mtu": profile.mtu,
        }
        try:
            target.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        except OSError as exc:
            raise ProfileStorageError(f"Failed to write profile '{profile.name}': {exc}") from exc
        return target

    def load(self, profile_name: str) -> PeerConfig:
        """Load and validate a single profile by name."""
        target = self._profile_path(profile_name)
        if not target.exists():
            raise ProfileStorageError(f"Profile '{profile_name}' does not exist at {target}.")

        try:
            raw = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ProfileStorageError(f"Failed to parse profile '{profile_name}': {exc}") from exc

        if not isinstance(raw, dict):
            raise ProfileStorageError(f"Malformed profile JSON in '{target}'.")

        try:
            return PeerConfig(
                name=str(raw.get("name", profile_name)),
                interface_name=str(raw.get("interface_name", "kerlyx0")),
                endpoint=str(raw.get("endpoint", "")),
                allowed_ips=str(raw.get("allowed_ips", "10.66.66.0/24")),
                client_address=str(raw.get("client_address", "10.66.66.2/32")),
                dns=raw.get("dns"),
                public_key=str(raw.get("public_key", "")),
                private_key_path=str(raw.get("private_key_path", "")),
                mtu=int(raw.get("mtu", 1420)),
            )
        except (TypeError, ValueError) as exc:
            raise ProfileStorageError(f"Invalid profile fields in '{target}': {exc}") from exc

    def list_profiles(self) -> list[str]:
        """Return sorted profile names available in storage_dir."""
        names = [path.stem for path in self._storage_dir.glob("*.json") if path.is_file()]
        return sorted(names)

    def delete(self, profile_name: str) -> None:
        """Delete a stored profile if present."""
        target = self._profile_path(profile_name)
        if not target.exists():
            raise ProfileStorageError(f"Profile '{profile_name}' was not found.")
        try:
            target.unlink()
        except OSError as exc:
            raise ProfileStorageError(f"Failed to delete profile '{profile_name}': {exc}") from exc