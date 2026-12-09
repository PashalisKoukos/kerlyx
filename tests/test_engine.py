import time

from kerlyx.core.engine import KerlyxEngine
from kerlyx.core.models import ConnectionState, PeerConfig
from kerlyx.network.mock_driver import MockTunnelDriver


def _wait_until(predicate, timeout_sec: float = 2.0) -> bool:
    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.05)
    return predicate()


def test_engine_connect_and_disconnect_lifecycle() -> None:
    logs: list[str] = []
    statuses: list[ConnectionState] = []

    driver = MockTunnelDriver(connect_delay_sec=0.05, disconnect_delay_sec=0.05, seed=42)
    engine = KerlyxEngine(
        driver=driver,
        on_log=logs.append,
        on_status=lambda snap: statuses.append(snap.state),
        stats_interval_sec=0.1,
    )

    profile = PeerConfig(name="lab-peer", endpoint="127.0.0.1:51820")
    engine.connect(profile)

    assert _wait_until(lambda: engine.get_status().state == ConnectionState.CONNECTED)
    assert engine.get_status().active_profile == "lab-peer"

    assert _wait_until(lambda: engine.get_status().stats.rx_bytes > 0)

    engine.disconnect()
    assert _wait_until(lambda: engine.get_status().state == ConnectionState.DISCONNECTED)
    assert engine.get_status().active_profile is None
    assert len(logs) >= 2
    engine.shutdown()