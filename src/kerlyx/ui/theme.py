from __future__ import annotations

from dataclasses import dataclass

from kerlyx.core.models import ConnectionState


@dataclass(frozen=True)
class ThemePalette:
    """Color tokens and typography settings for the Kerlyx desktop UI."""

    appearance_mode: str = "dark"
    color_theme: str = "blue"

    surface_panel: str = "#161b22"
    surface_card: str = "#1f2630"
    border_subtle: str = "#30363d"

    text_primary: str = "#e6edf3"
    text_muted: str = "#8b949e"

    state_disconnected: str = "#d29922"
    state_connecting: str = "#58a6ff"
    state_connected: str = "#3fb950"
    state_disconnecting: str = "#d29922"
    state_error: str = "#f85149"

    font_family: str = "Segoe UI"
    mono_font_family: str = "Consolas"


DEFAULT_THEME = ThemePalette()


def state_color(state: ConnectionState, palette: ThemePalette = DEFAULT_THEME) -> str:
    """Map a ConnectionState enum member to its status indicator color."""
    mapping: dict[ConnectionState, str] = {
        ConnectionState.DISCONNECTED: palette.state_disconnected,
        ConnectionState.CONNECTING: palette.state_connecting,
        ConnectionState.CONNECTED: palette.state_connected,
        ConnectionState.DISCONNECTING: palette.state_disconnecting,
        ConnectionState.ERROR: palette.state_error,
    }
    return mapping.get(state, palette.text_primary)


def format_bytes(num_bytes: int) -> str:
    """Format byte counts into readable binary units (B, KB, MB, GB)."""
    value = float(max(0, num_bytes))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024.0 or unit == "TB":
            if unit == "B":
                return f"{int(value)} {unit}"
            return f"{value:.1f} {unit}"
        value /= 1024.0
    return f"{int(value)} B"