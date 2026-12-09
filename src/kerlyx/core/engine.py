from __future__ import annotations

import logging
import threading
import time
from typing import Callable

from kerlyx.core.models import (
    ConnectionState,
    ConnectionStats,
    PeerConfig,
    TunnelStatus,
)
from kerlyx.network.base import DriverError, TunnelDriver

LogCallback = Callable[[str], None]
StatusCallback = Callable[[TunnelStatus], None]

logger = logging.getLogger(__name__)


class KerlyxEngine:
    """Thread-safe orchestrator managing tunnel state transitions and telemetry polling."""

    def __init__(
        self,
        driver: TunnelDriver,
        on_log: LogCallback | None = None,
        on_status: StatusCallback | None = None,
        stats_interval_sec: float = 1.5,
    ) -> None:
        if stats_interval_sec <= 0:
            raise ValueError("stats_interval_sec must be greater than 0.")

        self._driver = driver
        self._on_log = on_log
        self._on_status = on_status
        self._stats_interval_sec = stats_interval_sec

        self._lock = threading.Lock()
        self._stop_telemetry = threading.Event()
        self._worker_thread: threading.Thread | None = None
        self._telemetry_thread: threading.Thread | None = None
        self._active_profile: PeerConfig | None = None
        self._status = TunnelStatus(
            state=ConnectionState.DISCONNECTED,
            message="Ready",
        )

    @property
    def driver_name(self) -> str:
        return self._driver.name

    def get_status(self) -> TunnelStatus:
        """Return a consistent snapshot of the current tunnel status."""
        with self._lock:
            return self._status

    def _emit_log(self, message: str) -> None:
        timestamp = time.strftime("%H:%M:%S")
        formatted = f"[{timestamp}] {message}"
        logger.info(message)
        if self._on_log is not None:
            self._on_log(formatted)

    def _set_status_locked(
        self,
        *,
        state: ConnectionState | None = None,
        active_profile: str | None = None,
        clear_profile: bool = False,
        message: str | None = None,
        stats: ConnectionStats | None = None,
    ) -> TunnelStatus:
        """Update internal status while caller already holds self._lock."""
        next_state = state if state is not None else self._status.state
        if clear_profile:
            next_profile = None
        elif active_profile is not None:
            next_profile = active_profile
        else:
            next_profile = self._status.active_profile

        next_message = message if message is not None else self._status.message
        next_stats = stats if stats is not None else self._status.stats

        self._status = TunnelStatus(
            state=next_state,
            active_profile=next_profile,
            message=next_message,
            stats=next_stats,
        )
        return self._status

    def _set_status(
        self,
        *,
        state: ConnectionState | None = None,
        active_profile: str | None = None,
        clear_profile: bool = False,
        message: str | None = None,
        stats: ConnectionStats | None = None,
    ) -> None:
        """Update internal status and notify listener outside self._lock."""
        with self._lock:
            snapshot = self._set_status_locked(
                state=state,
                active_profile=active_profile,
                clear_profile=clear_profile,
                message=message,
                stats=stats,
            )

        if self._on_status is not None:
            self._on_status(snapshot)

    def connect(self, profile: PeerConfig) -> None:
        """Start an asynchronous connection sequence for the given peer profile."""
        with self._lock:
            if self._status.state != ConnectionState.DISCONNECTED:
                current_state = self._status.state.value
                should_return = True
                snapshot = None
            else:
                current_state = ""
                should_return = False
                snapshot = self._set_status_locked(
                    state=ConnectionState.CONNECTING,
                    active_profile=profile.name,
                    message=f"Validating environment for '{profile.name}'...",
                    stats=ConnectionStats(),
                )

        if should_return:
            self._emit_log(f"Connect ignored: engine is currently {current_state}.")
            return

        if snapshot is not None and self._on_status is not None:
            self._on_status(snapshot)

        self._stop_telemetry.clear()
        self._worker_thread = threading.Thread(
            target=self._connect_worker,
            args=(profile,),
            name="kerlyx-connect-worker",
            daemon=True,
        )
        self._worker_thread.start()

    def _connect_worker(self, profile: PeerConfig) -> None:
        try:
            ok, detail = self._driver.check_environment()
            if not ok:
                raise DriverError(detail)

            self._emit_log(
                f"Bringing up tunnel '{profile.name}' on interface '{profile.interface_name}' "
                f"-> {profile.endpoint} (driver={self._driver.name})"
            )
            self._set_status(
                state=ConnectionState.CONNECTING,
                active_profile=profile.name,
                message=f"Connecting to {profile.endpoint}...",
            )

            self._driver.connect(profile)
            initial_stats = self._driver.get_stats(profile)

            with self._lock:
                self._active_profile = profile

            self._set_status(
                state=ConnectionState.CONNECTED,
                active_profile=profile.name,
                message="Connected",
                stats=initial_stats,
            )
            self._emit_log(f"Tunnel '{profile.name}' is up and active.")
            self._start_telemetry_loop(profile)

        except DriverError as exc:
            with self._lock:
                self._active_profile = None
            self._set_status(
                state=ConnectionState.ERROR,
                active_profile=profile.name,
                message=str(exc),
            )
            self._emit_log(f"Driver error while connecting '{profile.name}': {exc}")

        except Exception as exc:
            with self._lock:
                self._active_profile = None
            self._set_status(
                state=ConnectionState.ERROR,
                active_profile=profile.name,
                message="Unexpected connection error",
            )
            logger.exception("Unexpected error during connect for profile '%s'", profile.name)
            self._emit_log(f"Unexpected error connecting '{profile.name}': {exc}")

    def disconnect(self) -> None:
        """Start an asynchronous disconnect sequence and stop telemetry polling."""
        with self._lock:
            if self._status.state not in (ConnectionState.CONNECTED, ConnectionState.ERROR):
                should_return = True
                profile = None
                snapshot = None
            else:
                should_return = False
                profile = self._active_profile
                snapshot = self._set_status_locked(
                    state=ConnectionState.DISCONNECTING,
                    message="Disconnecting tunnel...",
                )

        if should_return:
            self._emit_log("Disconnect ignored: no active or recoverable tunnel session.")
            return

        if snapshot is not None and self._on_status is not None:
            self._on_status(snapshot)

        self._stop_telemetry.set()
        self._worker_thread = threading.Thread(
            target=self._disconnect_worker,
            args=(profile,),
            name="kerlyx-disconnect-worker",
            daemon=True,
        )
        self._worker_thread.start()

    def _disconnect_worker(self, profile: PeerConfig | None) -> None:
        try:
            self._emit_log("Tearing down tunnel and cleaning up state...")
            if profile is not None:
                self._driver.disconnect(profile)

            with self._lock:
                self._active_profile = None

            self._set_status(
                state=ConnectionState.DISCONNECTED,
                clear_profile=True,
                message="Disconnected",
                stats=ConnectionStats(),
            )
            self._emit_log("Tunnel disconnected cleanly.")

        except DriverError as exc:
            self._set_status(
                state=ConnectionState.ERROR,
                message=str(exc),
            )
            self._emit_log(f"Driver error during disconnect: {exc}")

        except Exception as exc:
            self._set_status(
                state=ConnectionState.ERROR,
                message="Unexpected disconnect error",
            )
            logger.exception("Unexpected error during disconnect")
            self._emit_log(f"Unexpected error during disconnect: {exc}")

    def _start_telemetry_loop(self, profile: PeerConfig) -> None:
        def _poll() -> None:
            while not self._stop_telemetry.wait(self._stats_interval_sec):
                current_state = self.get_status().state
                if current_state != ConnectionState.CONNECTED:
                    break
                try:
                    stats = self._driver.get_stats(profile)
                    if self.get_status().state == ConnectionState.CONNECTED:
                        self._set_status(stats=stats)
                except Exception as exc:
                    self._emit_log(f"Telemetry poll warning: {exc}")
                    break

        self._telemetry_thread = threading.Thread(
            target=_poll,
            name="kerlyx-telemetry",
            daemon=True,
        )
        self._telemetry_thread.start()

    def shutdown(self, timeout_sec: float = 3.0) -> None:
        """Stop background threads cleanly on application exit."""
        self._stop_telemetry.set()
        with self._lock:
            profile = self._active_profile
            state = self._status.state

        if state in (ConnectionState.CONNECTED, ConnectionState.CONNECTING) and profile is not None:
            try:
                self._driver.disconnect(profile)
            except Exception as exc:
                logger.warning("Cleanup disconnect on shutdown failed: %s", exc)

        if self._worker_thread is not None and self._worker_thread.is_alive():
            self._worker_thread.join(timeout=timeout_sec)
        if self._telemetry_thread is not None and self._telemetry_thread.is_alive():
            self._telemetry_thread.join(timeout=timeout_sec)