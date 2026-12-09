from __future__ import annotations

import os
import queue
from pathlib import Path
from tkinter import filedialog
from typing import Literal

import customtkinter as ctk

from kerlyx.core.crypto import KeyValidationError, validate_peer_keys
from kerlyx.core.engine import KerlyxEngine
from kerlyx.core.models import ConnectionState, PeerConfig, TunnelStatus
from kerlyx.network.base import TunnelDriver
from kerlyx.network.mock_driver import MockTunnelDriver
from kerlyx.network.wg_driver import WindowsWireGuardDriver
from kerlyx.storage.config_repo import ProfileRepository, ProfileStorageError
from kerlyx.ui.theme import DEFAULT_THEME, ThemePalette, format_bytes, state_color

BackendChoice = Literal["Auto (WG / Mock)", "Mock Local Lab", "Windows WireGuard"]


class KerlyxWindow(ctk.CTk):
    """Main desktop application window for Kerlyx."""

    def __init__(
        self,
        palette: ThemePalette = DEFAULT_THEME,
        repository: ProfileRepository | None = None,
    ) -> None:
        super().__init__()
        self._palette = palette
        self._repo = repository if repository is not None else ProfileRepository()
        self._events: queue.Queue[tuple[str, object]] = queue.Queue()

        self.title("Kerlyx — Local WireGuard Tunnel Controller")
        self.geometry("820x620")
        self.minsize(700, 520)

        ctk.set_appearance_mode(self._palette.appearance_mode)
        ctk.set_default_color_theme(self._palette.color_theme)

        self._active_driver: TunnelDriver = MockTunnelDriver()
        self._engine = self._build_engine("Auto (WG / Mock)")

        self._build_layout()
        self._refresh_profile_list()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(100, self._drain_events)

    def _resolve_driver(self, choice: BackendChoice) -> tuple[TunnelDriver, str]:
        if choice == "Mock Local Lab":
            return MockTunnelDriver(), "Using Mock Local Lab driver."

        if choice == "Windows WireGuard":
            wg = WindowsWireGuardDriver()
            ok, reason = wg.check_environment()
            if not ok:
                return (
                    MockTunnelDriver(),
                    f"Windows WireGuard unavailable ({reason}). Falling back to Mock driver.",
                )
            return wg, "Using Windows WireGuard driver."

        if os.name == "nt":
            wg = WindowsWireGuardDriver()
            ok, _ = wg.check_environment()
            if ok:
                return wg, "Auto-selected Windows WireGuard driver."
        return MockTunnelDriver(), "Auto-selected Mock Local Lab driver."

    def _build_engine(self, choice: BackendChoice) -> KerlyxEngine:
        driver, _ = self._resolve_driver(choice)
        self._active_driver = driver
        return KerlyxEngine(
            driver=driver,
            on_log=lambda line: self._events.put(("log", line)),
            on_status=lambda snap: self._events.put(("status", snap)),
            stats_interval_sec=1.5,
        )

    def _build_profile_from_inputs(self) -> PeerConfig:
        name = self._profile_entry.get().strip() or "local-lab-peer"
        endpoint = self._endpoint_entry.get().strip() or "127.0.0.1:51820"
        allowed_ips = self._allowed_entry.get().strip() or "10.66.66.0/24"
        client_address = self._address_entry.get().strip() or "10.66.66.2/32"
        dns_raw = self._dns_entry.get().strip()
        dns = dns_raw if dns_raw else None
        public_key = self._pubkey_entry.get().strip()
        private_key_path = self._privkey_path_entry.get().strip()

        return PeerConfig(
            name=name,
            interface_name="kerlyx0",
            endpoint=endpoint,
            allowed_ips=allowed_ips,
            client_address=client_address,
            dns=dns,
            public_key=public_key,
            private_key_path=private_key_path,
            mtu=1420,
        )

    def _apply_profile_to_inputs(self, profile: PeerConfig) -> None:
        self._profile_entry.delete(0, "end")
        self._profile_entry.insert(0, profile.name)

        self._endpoint_entry.delete(0, "end")
        self._endpoint_entry.insert(0, profile.endpoint)

        self._allowed_entry.delete(0, "end")
        self._allowed_entry.insert(0, profile.allowed_ips)

        self._address_entry.delete(0, "end")
        self._address_entry.insert(0, profile.client_address)

        self._dns_entry.delete(0, "end")
        if profile.dns:
            self._dns_entry.insert(0, profile.dns)

        self._pubkey_entry.delete(0, "end")
        if profile.public_key:
            self._pubkey_entry.insert(0, profile.public_key)

        self._privkey_path_entry.delete(0, "end")
        if profile.private_key_path:
            self._privkey_path_entry.insert(0, profile.private_key_path)

    def _refresh_profile_list(self, select_name: str | None = None) -> None:
        names = self._repo.list_profiles()
        values = names if names else ["(no saved profiles)"]
        self._saved_profiles_menu.configure(values=values)
        if select_name and select_name in names:
            self._saved_profiles_var.set(select_name)
        elif names:
            self._saved_profiles_var.set(names[0])
        else:
            self._saved_profiles_var.set("(no saved profiles)")

    def _build_layout(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(4, weight=1)

        # Header bar
        header = ctk.CTkFrame(self, fg_color=self._palette.surface_panel)
        header.grid(row=0, column=0, padx=16, pady=(16, 8), sticky="ew")
        header.grid_columnconfigure(1, weight=1)

        title_lbl = ctk.CTkLabel(
            header,
            text="KERLYX",
            font=ctk.CTkFont(family=self._palette.font_family, size=22, weight="bold"),
        )
        title_lbl.grid(row=0, column=0, padx=16, pady=12, sticky="w")

        self._status_lbl = ctk.CTkLabel(
            header,
            text="DISCONNECTED — Ready",
            text_color=state_color(ConnectionState.DISCONNECTED, self._palette),
            font=ctk.CTkFont(family=self._palette.font_family, size=13, weight="bold"),
        )
        self._status_lbl.grid(row=0, column=1, padx=16, pady=12, sticky="e")

        # Saved profiles bar
        profiles_bar = ctk.CTkFrame(self, fg_color=self._palette.surface_panel)
        profiles_bar.grid(row=1, column=0, padx=16, pady=6, sticky="ew")
        profiles_bar.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(profiles_bar, text="Saved Profiles:").grid(
            row=0, column=0, padx=(12, 8), pady=8, sticky="w"
        )
        self._saved_profiles_var = ctk.StringVar(value="(no saved profiles)")
        self._saved_profiles_menu = ctk.CTkOptionMenu(
            profiles_bar,
            values=["(no saved profiles)"],
            variable=self._saved_profiles_var,
        )
        self._saved_profiles_menu.grid(row=0, column=1, padx=6, pady=8, sticky="ew")

        load_btn = ctk.CTkButton(
            profiles_bar,
            text="Load",
            command=self._on_load_profile,
            width=85,
        )
        load_btn.grid(row=0, column=2, padx=6, pady=8)

        save_btn = ctk.CTkButton(
            profiles_bar,
            text="Save",
            command=self._on_save_profile,
            width=85,
        )
        save_btn.grid(row=0, column=3, padx=(6, 12), pady=8)

        # Peer & key configuration form
        form = ctk.CTkFrame(self, fg_color=self._palette.surface_card)
        form.grid(row=2, column=0, padx=16, pady=6, sticky="ew")
        form.grid_columnconfigure(1, weight=1)
        form.grid_columnconfigure(3, weight=1)

        ctk.CTkLabel(form, text="Profile Name:").grid(
            row=0, column=0, padx=(12, 6), pady=(10, 6), sticky="w"
        )
        self._profile_entry = ctk.CTkEntry(form, placeholder_text="local-lab-peer")
        self._profile_entry.insert(0, "local-lab-peer")
        self._profile_entry.grid(row=0, column=1, padx=(0, 12), pady=(10, 6), sticky="ew")

        ctk.CTkLabel(form, text="Endpoint:").grid(
            row=0, column=2, padx=(6, 6), pady=(10, 6), sticky="w"
        )
        self._endpoint_entry = ctk.CTkEntry(form, placeholder_text="127.0.0.1:51820")
        self._endpoint_entry.insert(0, "127.0.0.1:51820")
        self._endpoint_entry.grid(row=0, column=3, padx=(0, 12), pady=(10, 6), sticky="ew")

        ctk.CTkLabel(form, text="Client IP:").grid(
            row=1, column=0, padx=(12, 6), pady=6, sticky="w"
        )
        self._address_entry = ctk.CTkEntry(form, placeholder_text="10.66.66.2/32")
        self._address_entry.insert(0, "10.66.66.2/32")
        self._address_entry.grid(row=1, column=1, padx=(0, 12), pady=6, sticky="ew")

        ctk.CTkLabel(form, text="Allowed IPs:").grid(
            row=1, column=2, padx=(6, 6), pady=6, sticky="w"
        )
        self._allowed_entry = ctk.CTkEntry(form, placeholder_text="10.66.66.0/24")
        self._allowed_entry.insert(0, "10.66.66.0/24")
        self._allowed_entry.grid(row=1, column=3, padx=(0, 12), pady=6, sticky="ew")

        ctk.CTkLabel(form, text="Peer PubKey:").grid(
            row=2, column=0, padx=(12, 6), pady=6, sticky="w"
        )
        self._pubkey_entry = ctk.CTkEntry(
            form, placeholder_text="44-char base64 peer public key"
        )
        self._pubkey_entry.grid(row=2, column=1, padx=(0, 12), pady=6, sticky="ew")

        ctk.CTkLabel(form, text="DNS:").grid(
            row=2, column=2, padx=(6, 6), pady=6, sticky="w"
        )
        self._dns_entry = ctk.CTkEntry(form, placeholder_text="1.1.1.1 (optional)")
        self._dns_entry.insert(0, "1.1.1.1")
        self._dns_entry.grid(row=2, column=3, padx=(0, 12), pady=6, sticky="ew")

        ctk.CTkLabel(form, text="Private Key:").grid(
            row=3, column=0, padx=(12, 6), pady=(6, 10), sticky="w"
        )
        self._privkey_path_entry = ctk.CTkEntry(
            form, placeholder_text=r"C:\Users\<user>\.kerlyx\keys\client.key"
        )
        self._privkey_path_entry.grid(row=3, column=1, columnspan=2, padx=(0, 6), pady=(6, 10), sticky="ew")

        browse_btn = ctk.CTkButton(
            form,
            text="Browse Key...",
            command=self._on_browse_key,
            width=120,
        )
        browse_btn.grid(row=3, column=3, padx=(6, 12), pady=(6, 10), sticky="e")

        # Driver & connect bar
        action_bar = ctk.CTkFrame(self, fg_color=self._palette.surface_panel)
        action_bar.grid(row=3, column=0, padx=16, pady=6, sticky="ew")
        action_bar.grid_columnconfigure(1, weight=1)

        self._backend_var = ctk.StringVar(value="Auto (WG / Mock)")
        backend_menu = ctk.CTkOptionMenu(
            action_bar,
            values=["Auto (WG / Mock)", "Mock Local Lab", "Windows WireGuard"],
            variable=self._backend_var,
            command=self._on_backend_change,
        )
        backend_menu.grid(row=0, column=0, padx=(12, 8), pady=8, sticky="w")

        self._rx_lbl = ctk.CTkLabel(action_bar, text="RX: 0 B")
        self._rx_lbl.grid(row=0, column=1, padx=6, pady=8)

        self._tx_lbl = ctk.CTkLabel(action_bar, text="TX: 0 B")
        self._tx_lbl.grid(row=0, column=2, padx=6, pady=8)

        self._uptime_lbl = ctk.CTkLabel(action_bar, text="Uptime: 0s")
        self._uptime_lbl.grid(row=0, column=3, padx=6, pady=8)

        self._action_btn = ctk.CTkButton(
            action_bar,
            text="Connect",
            command=self._on_toggle_connection,
            width=140,
        )
        self._action_btn.grid(row=0, column=4, padx=(8, 12), pady=8, sticky="e")

        # Log console
        self._log_box = ctk.CTkTextbox(
            self,
            state="disabled",
            font=ctk.CTkFont(family=self._palette.mono_font_family, size=12),
        )
        self._log_box.grid(row=4, column=0, padx=16, pady=(6, 16), sticky="nsew")

        self._append_log(f"Kerlyx initialized with driver '{self._active_driver.name}'.")

    def _on_browse_key(self) -> None:
        initial_dir = Path.home() / ".kerlyx" / "keys"
        initial_dir.mkdir(parents=True, exist_ok=True)
        selected = filedialog.askopenfilename(
            title="Select WireGuard Private Key File",
            initialdir=str(initial_dir),
            filetypes=[("Key files", "*.key *.priv *.txt"), ("All files", "*.*")],
        )
        if selected:
            self._privkey_path_entry.delete(0, "end")
            self._privkey_path_entry.insert(0, selected)

    def _on_save_profile(self) -> None:
        try:
            profile = self._build_profile_from_inputs()
            saved_path = self._repo.save(profile)
        except (ValueError, ProfileStorageError) as exc:
            self._append_log(f"Save profile failed: {exc}")
            return

        self._refresh_profile_list(select_name=profile.name)
        self._append_log(f"Saved profile '{profile.name}' to '{saved_path}'.")

    def _on_load_profile(self) -> None:
        chosen = self._saved_profiles_var.get()
        if not chosen or chosen == "(no saved profiles)":
            self._append_log("No saved profile selected to load.")
            return
        try:
            profile = self._repo.load(chosen)
        except ProfileStorageError as exc:
            self._append_log(f"Load profile failed: {exc}")
            return

        self._apply_profile_to_inputs(profile)
        self._append_log(f"Loaded profile '{profile.name}'.")

    def _on_backend_change(self, selected: str) -> None:
        current_state = self._engine.get_status().state
        if current_state != ConnectionState.DISCONNECTED:
            self._append_log("Disconnect the active tunnel before switching backend driver.")
            return

        self._engine.shutdown()
        choice: BackendChoice = "Auto (WG / Mock)"
        if selected in ("Auto (WG / Mock)", "Mock Local Lab", "Windows WireGuard"):
            choice = selected  # type: ignore[assignment]

        driver, note = self._resolve_driver(choice)
        self._active_driver = driver
        self._engine = KerlyxEngine(
            driver=driver,
            on_log=lambda line: self._events.put(("log", line)),
            on_status=lambda snap: self._events.put(("status", snap)),
            stats_interval_sec=1.5,
        )
        self._append_log(note)

    def _on_toggle_connection(self) -> None:
        state = self._engine.get_status().state
        if state == ConnectionState.CONNECTED:
            self._action_btn.configure(state="disabled")
            self._engine.disconnect()
        elif state in (ConnectionState.DISCONNECTED, ConnectionState.ERROR):
            try:
                profile = self._build_profile_from_inputs()
                if isinstance(self._active_driver, WindowsWireGuardDriver):
                    validate_peer_keys(profile)
            except (ValueError, KeyValidationError) as exc:
                self._append_log(f"Configuration check failed: {exc}")
                return

            self._action_btn.configure(state="disabled")
            self._engine.connect(profile)

    def _append_log(self, line: str) -> None:
        self._log_box.configure(state="normal")
        self._log_box.insert("end", line + "\n")
        self._log_box.see("end")
        self._log_box.configure(state="disabled")

    def _render_status(self, status: TunnelStatus) -> None:
        self._status_lbl.configure(
            text=f"{status.state.value} — {status.message}",
            text_color=state_color(status.state, self._palette),
        )

        self._rx_lbl.configure(text=f"RX: {format_bytes(status.stats.rx_bytes)}")
        self._tx_lbl.configure(text=f"TX: {format_bytes(status.stats.tx_bytes)}")
        uptime = status.stats.uptime_seconds if status.stats.uptime_seconds is not None else 0
        self._uptime_lbl.configure(text=f"Uptime: {uptime}s")

        if status.state == ConnectionState.CONNECTED:
            self._action_btn.configure(text="Disconnect", state="normal")
        elif status.state in (ConnectionState.DISCONNECTED, ConnectionState.ERROR):
            self._action_btn.configure(text="Connect", state="normal")
        else:
            self._action_btn.configure(state="disabled")

    def _drain_events(self) -> None:
        while not self._events.empty():
            kind, payload = self._events.get_nowait()
            if kind == "log" and isinstance(payload, str):
                self._append_log(payload)
            elif kind == "status" and isinstance(payload, TunnelStatus):
                self._render_status(payload)
        self.after(100, self._drain_events)

    def _on_close(self) -> None:
        self._engine.shutdown()
        self.destroy()