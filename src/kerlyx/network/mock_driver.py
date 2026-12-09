from __future__ import annotations

import random
import time

from kerlyx.core.models import ConnectionStats, PeerConfig
from kerlyx.network.base import DriverError, TunnelDriver


class MockTunnelDriver(TunnelDriver):
    """Simulated local tunnel driver for development, demos, and UI/engine testing."""

    def __init__(
        self,
        connect_delay_sec: float = 0.4,
        disconnect_delay_sec: float = 0.25,
        seed: int | None = None,
    ) -> None:
        self._connect_delay_sec = connect_delay_sec
        self._disconnect_delay_sec = disconnect_delay_sec
        self._rng = random.Random(seed)
        self._active_interface: str | None = None
        self._connected_at: float | None = None
        self._rx_bytes: int = 0
        self._tx_bytes: int = 0

    @property
    def name(self) -> str:
        return "mock-local-driver"

    def check_environment(self) -> tuple[bool, str]:
        return True, "Mock tunnel environment ready (no elevated privileges required)."

    def connect(self, profile: PeerConfig) -> None:
        if self._active_interface is not None:
            raise DriverError(f"Interface '{self._active_interface}' is already active.")

        time.sleep(self._connect_delay_sec)
        self._active_interface = profile.interface_name
        self._connected_at = time.monotonic()
        self._rx_bytes = 2048
        self._tx_bytes = 1536

    def disconnect(self, profile: PeerConfig) -> None:
        time.sleep(self._disconnect_delay_sec)
        self._active_interface = None
        self._connected_at = None
        self._rx_bytes = 0
        self._tx_bytes = 0

    def get_stats(self, profile: PeerConfig) -> ConnectionStats:
        if self._active_interface is None or self._connected_at is None:
            return ConnectionStats()

        self._tx_bytes += self._rng.randint(512, 4096)
        self._rx_bytes += self._rng.randint(1024, 8192)
        uptime = max(0, int(time.monotonic() - self._connected_at))
        latency = round(self._rng.uniform(3.5, 16.5), 1)

        return ConnectionStats(
            rx_bytes=self._rx_bytes,
            tx_bytes=self._tx_bytes,
            latency_ms=latency,
            uptime_seconds=uptime,
        )