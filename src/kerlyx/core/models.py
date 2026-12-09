from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class ConnectionState(str, Enum):
    """Lifecycle states of a local tunnel connection."""

    DISCONNECTED = "DISCONNECTED"
    CONNECTING = "CONNECTING"
    CONNECTED = "CONNECTED"
    DISCONNECTING = "DISCONNECTING"
    ERROR = "ERROR"


@dataclass(frozen=True)
class PeerConfig:
    """Configuration parameters for a WireGuard or local lab peer."""

    name: str
    interface_name: str = "kerlyx0"
    endpoint: str = "127.0.0.1:51820"
    allowed_ips: str = "10.66.66.0/24"
    client_address: str = "10.66.66.2/32"
    dns: str | None = None
    public_key: str = ""
    private_key_path: str = ""
    mtu: int = 1420

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("PeerConfig 'name' must not be empty.")
        if not self.interface_name.strip():
            raise ValueError("PeerConfig 'interface_name' must not be empty.")
        if ":" not in self.endpoint:
            raise ValueError(f"Invalid endpoint '{self.endpoint}'. Expected '<host>:<port>'.")
        if not (1 <= self.mtu <= 65535):
            raise ValueError(f"Invalid MTU '{self.mtu}'. Expected value between 1 and 65535.")


@dataclass(frozen=True)
class ConnectionStats:
    """Point-in-time telemetry for an active or recent tunnel."""

    rx_bytes: int = 0
    tx_bytes: int = 0
    latency_ms: float | None = None
    uptime_seconds: int | None = None


@dataclass(frozen=True)
class TunnelStatus:
    """Immutable snapshot of engine state exposed to callers and UI layers."""

    state: ConnectionState = ConnectionState.DISCONNECTED
    active_profile: str | None = None
    message: str = "Ready"
    stats: ConnectionStats = field(default_factory=ConnectionStats)