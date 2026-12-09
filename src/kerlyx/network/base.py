from __future__ import annotations

from abc import ABC, abstractmethod

from kerlyx.core.models import ConnectionStats, PeerConfig


class DriverError(RuntimeError):
    """Raised when a tunnel driver encounters a system, permission, or command failure."""


class TunnelDriver(ABC):
    """Abstract backend contract for managing local WireGuard or simulated tunnels."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Human-readable identifier for this driver implementation."""

    @abstractmethod
    def check_environment(self) -> tuple[bool, str]:
        """Verify required binaries, kernel modules, or OS privileges before connecting."""

    @abstractmethod
    def connect(self, profile: PeerConfig) -> None:
        """Establish and bring up the tunnel interface for the specified peer profile."""

    @abstractmethod
    def disconnect(self, profile: PeerConfig) -> None:
        """Tear down the tunnel interface and clean up routing or runtime state."""

    @abstractmethod
    def get_stats(self, profile: PeerConfig) -> ConnectionStats:
        """Retrieve current byte counters, latency, and uptime metrics."""