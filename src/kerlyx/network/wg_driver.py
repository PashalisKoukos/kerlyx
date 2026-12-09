from __future__ import annotations

import ctypes
import logging
import os
import shutil
import subprocess
import time
from pathlib import Path

from kerlyx.core.crypto import KeyValidationError, validate_peer_keys
from kerlyx.core.models import ConnectionStats, PeerConfig
from kerlyx.network.base import DriverError, TunnelDriver

logger = logging.getLogger(__name__)

_DEFAULT_WG_DIR = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "WireGuard"


class WindowsWireGuardDriver(TunnelDriver):
    """Production-oriented WireGuard backend driver for Windows using wireguard.exe and wg.exe."""

    def __init__(
        self,
        wg_exe: Path | None = None,
        wireguard_exe: Path | None = None,
        runtime_dir: Path | None = None,
        command_timeout_sec: float = 15.0,
    ) -> None:
        self._wg_exe = wg_exe or self._resolve_binary("wg.exe", _DEFAULT_WG_DIR / "wg.exe")
        self._wireguard_exe = wireguard_exe or self._resolve_binary(
            "wireguard.exe", _DEFAULT_WG_DIR / "wireguard.exe"
        )
        self._runtime_dir = runtime_dir or (Path.home() / ".kerlyx" / "runtime")
        self._runtime_dir.mkdir(parents=True, exist_ok=True)
        self._command_timeout_sec = command_timeout_sec
        self._connected_since: dict[str, float] = {}

    @property
    def name(self) -> str:
        return "windows-wireguard-driver"

    @staticmethod
    def _resolve_binary(binary_name: str, fallback: Path) -> Path:
        found = shutil.which(binary_name)
        if found:
            return Path(found)
        return fallback

    @staticmethod
    def is_windows_admin() -> bool:
        """Return True when executing with Administrator privileges on Windows."""
        if os.name != "nt":
            return False
        try:
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except Exception:
            return False

    def check_environment(self) -> tuple[bool, str]:
        if os.name != "nt":
            return False, "WindowsWireGuardDriver requires a Windows host."
        if not self._wg_exe.exists():
            return False, f"WireGuard CLI not found at '{self._wg_exe}'. Install WireGuard for Windows."
        if not self._wireguard_exe.exists():
            return (
                False,
                f"WireGuard service binary not found at '{self._wireguard_exe}'. Install WireGuard for Windows.",
            )
        if not self.is_windows_admin():
            return (
                False,
                "Administrator privileges are required to install/remove WireGuard tunnel services on Windows.",
            )
        return True, "WireGuard binaries and Administrator privileges verified."

    def _run_cmd(self, args: list[str]) -> subprocess.CompletedProcess[str]:
        try:
            completed = subprocess.run(
                args,
                capture_output=True,
                text=True,
                timeout=self._command_timeout_sec,
                check=False,
            )
        except FileNotFoundError as exc:
            raise DriverError(f"Executable not found: {args[0]}") from exc
        except subprocess.TimeoutExpired as exc:
            raise DriverError(f"Command timed out: {' '.join(args)}") from exc
        except OSError as exc:
            raise DriverError(f"Failed executing '{' '.join(args)}': {exc}") from exc

        if completed.returncode != 0:
            stderr = (completed.stderr or completed.stdout or "").strip()
            raise DriverError(f"Command failed ({' '.join(args)}): {stderr or 'non-zero exit code'}")
        return completed

    def _build_config_text(self, profile: PeerConfig) -> str:
        try:
            private_key, peer_public_key = validate_peer_keys(profile)
        except KeyValidationError as exc:
            raise DriverError(str(exc)) from exc

        interface_lines = [
            "[Interface]",
            f"Address = {profile.client_address}",
            f"MTU = {profile.mtu}",
            f"PrivateKey = {private_key}",
        ]
        if profile.dns:
            interface_lines.append(f"DNS = {profile.dns}")

        peer_lines = [
            "",
            "[Peer]",
            f"PublicKey = {peer_public_key}",
            f"Endpoint = {profile.endpoint}",
            f"AllowedIPs = {profile.allowed_ips}",
            "PersistentKeepalive = 25",
        ]
        return "\n".join(interface_lines + peer_lines) + "\n"

    def _config_file_for(self, interface_name: str) -> Path:
        return self._runtime_dir / f"{interface_name}.conf"

    def connect(self, profile: PeerConfig) -> None:
        ok, reason = self.check_environment()
        if not ok:
            raise DriverError(reason)

        conf_path = self._config_file_for(profile.interface_name)
        conf_content = self._build_config_text(profile)

        try:
            conf_path.write_text(conf_content, encoding="utf-8")
        except OSError as exc:
            raise DriverError(f"Failed to write runtime config '{conf_path}': {exc}") from exc

        logger.info("Installing WireGuard tunnel service from '%s'", conf_path)
        try:
            self._run_cmd([str(self._wireguard_exe), "/installtunnelservice", str(conf_path)])
        except DriverError:
            conf_path.unlink(missing_ok=True)
            raise

        self._connected_since[profile.interface_name] = time.monotonic()

    def disconnect(self, profile: PeerConfig) -> None:
        conf_path = self._config_file_for(profile.interface_name)
        errors: list[str] = []

        if self._wireguard_exe.exists():
            try:
                self._run_cmd([str(self._wireguard_exe), "/uninstalltunnelservice", profile.interface_name])
            except DriverError as exc:
                errors.append(str(exc))

        self._connected_since.pop(profile.interface_name, None)

        if conf_path.exists():
            try:
                conf_path.unlink()
            except OSError as exc:
                errors.append(f"Failed removing temporary config '{conf_path}': {exc}")

        if errors:
            raise DriverError("; ".join(errors))

    def _read_latest_handshake_age(self, interface_name: str) -> int | None:
        try:
            proc = self._run_cmd([str(self._wg_exe), "show", interface_name, "latest-handshakes"])
        except DriverError:
            return None

        now_epoch = int(time.time())
        ages: list[int] = []
        for line in proc.stdout.splitlines():
            parts = line.strip().split("\t")
            if len(parts) >= 2:
                try:
                    epoch_sec = int(parts[1])
                except ValueError:
                    continue
                if epoch_sec > 0:
                    ages.append(max(0, now_epoch - epoch_sec))
        return min(ages) if ages else None

    def get_stats(self, profile: PeerConfig) -> ConnectionStats:
        ok, _ = self.check_environment()
        if not ok:
            return ConnectionStats()

        try:
            proc = self._run_cmd([str(self._wg_exe), "show", profile.interface_name, "transfer"])
        except DriverError:
            return ConnectionStats()

        rx_total = 0
        tx_total = 0
        for line in proc.stdout.splitlines():
            parts = line.strip().split("\t")
            if len(parts) >= 3:
                try:
                    rx_total += int(parts[1])
                    tx_total += int(parts[2])
                except ValueError:
                    continue

        started_at = self._connected_since.get(profile.interface_name)
        uptime = max(0, int(time.monotonic() - started_at)) if started_at is not None else None
        handshake_age = self._read_latest_handshake_age(profile.interface_name)
        if handshake_age is not None and uptime is None:
            uptime = handshake_age

        return ConnectionStats(
            rx_bytes=rx_total,
            tx_bytes=tx_total,
            latency_ms=None,
            uptime_seconds=uptime,
        )