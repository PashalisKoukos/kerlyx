# Kerlyx

[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Platform: Windows](https://img.shields.io/badge/platform-Windows-0078D6?logo=windows&logoColor=white)](https://www.microsoft.com/windows)
[![WireGuard](https://img.shields.io/badge/protocol-WireGuard-88171A?logo=wireguard&logoColor=white)](https://www.wireguard.com/)
[![Docker Lab: WSL2](https://img.shields.io/badge/lab-Docker%20%2F%20WSL2-2496ED?logo=docker&logoColor=white)](https://www.docker.com/)
[![Tests: pytest](https://img.shields.io/badge/tests-pytest-0A9EDC?logo=pytest&logoColor=white)](https://docs.pytest.org/)

<img width="2048" height="512" alt="image" src="https://github.com/user-attachments/assets/7002f10a-fd0d-48bc-b58e-b21cf7f08142" />

**Kerlyx** is a modular Windows desktop WireGuard tunnel controller built in Python (`src` layout). It supports both a local mock driver for UI/state-machine testing and a real `WindowsWireGuardDriver` integrated with `wireguard.exe` and `wg.exe` (requiring Administrator privileges).

---

## Key Features

- **Thread-Safe Orchestration & Telemetry (`KerlyxEngine`):** Manages connection lifecycle states (`DISCONNECTED`, `CONNECTING`, `CONNECTED`, `DISCONNECTING`, `ERROR`), background worker threads, clean shutdown hooks, and periodic telemetry polling without UI blocking or lock deadlocks.
- **Pluggable Tunnel Drivers:**
  - `WindowsWireGuardDriver`: Provisions and tears down live Windows WireGuard tunnels via `wireguard.exe` / `wg.exe` and queries live interface status.
  - `MockTunnelDriver`: Simulates tunnel state transitions and traffic/uptime telemetry locally for development and testing without root/admin rights or system interface changes.
- **Key Format & File Validation (`crypto.py`):** Enforces valid 44-character Base64 WireGuard keys (decoding to 32 bytes) and safely reads key files across common text encodings.
- **Profile Persistence (`ProfileRepository`):** Saves and loads named tunnel/peer profiles so configurations can be reused across sessions.
- **Desktop GUI (`KerlyxWindow`):** CustomTkinter interface featuring profile management (`Save` / `Load`), peer & key inputs with file picker (`Browse Key...`), driver selection (`Auto (WG / Mock)`, `Mock Local Lab`, `Windows WireGuard`), live `RX` / `TX` / `Uptime` indicators, and a real-time log console.
- **Local Docker Lab Support:** Designed to work alongside a local `linuxserver/wireguard` Docker container running in WSL2 for realistic end-to-end handshake and tunnel testing.

---

## Architecture Overview

```text
kerlyx/
├── src/
│   └── kerlyx/
│       ├── core/          # Domain models (models.py), key validation (crypto.py),
│       │                  # and thread-safe engine + telemetry (engine.py)
│       ├── network/       # TunnelDriver interface (base.py), MockTunnelDriver
│       │                  # (mock_driver.py), and WindowsWireGuardDriver (wg_driver.py)
│       ├── storage/       # Profile persistence repository (config_repo.py)
│       └── ui/            # CustomTkinter desktop application (app.py, theme.py)
├── tests/                 # Automated unit test suite (pytest)
├── lab/                   # Local Docker Compose WireGuard lab for WSL2
├── pyproject.toml
└── README.md
```

---

## Prerequisites

1. **Operating System:** Windows 10/11 with Python installed in a virtual environment (`.venv`).
2. **Python Dependencies:** Install project and test dependencies inside `.venv` (`customtkinter`, `pytest`, etc.).
3. **Real WireGuard Mode (`WindowsWireGuardDriver`):**
   - **WireGuard for Windows** installed so `wireguard.exe` and `wg.exe` are available.
   - **Administrator privileges** in the terminal/PowerShell session launching Kerlyx (required to manage Windows tunnel services and network interfaces).
4. **Local Lab (Optional, for real peer testing):** Docker Desktop / Docker Engine running inside WSL2 with the `linuxserver/wireguard` service exposed on UDP port `51820`.

---

## Installation & Setup

From PowerShell inside the project root:

```powershell
cd C:\Users\30697\PycharmProjects\kerlyx
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e .
```

*(If PowerShell blocks `.ps1` activation scripts due to execution policy, either run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` before `.\.venv\Scripts\Activate.ps1` or invoke `.\.venv\Scripts\python.exe` directly.)*

---

## Running Kerlyx

### 1. Prepare Client Key File (for Real WireGuard Mode)
WireGuard keys must be standard **44-character Base64 strings** (representing 32 bytes). Store the client private key outside the Git repository, e.g.:

```powershell
New-Item -ItemType Directory -Force -Path "$env:USERPROFILE\.kerlyx\keys" | Out-Null
```

Place the 44-character Base64 client private key in `%USERPROFILE%\.kerlyx\keys\kerlyx-client.key` (no extra spaces, headers, or non-ASCII characters).

### 2. Launch the Application
For **real tunnel management** (`WindowsWireGuardDriver`), open **PowerShell as Administrator** and run:

```powershell
cd C:\Users\30697\PycharmProjects\kerlyx
.\.venv\Scripts\python.exe -m kerlyx
```

### 3. Configure & Connect
In the Kerlyx window:
- Set **Profile Name**, **Endpoint** (e.g., `127.0.0.1:51820`), **Client IP** (e.g., `10.66.66.2/32`), and **Allowed IPs** (e.g., `10.66.66.2/32` or `10.66.66.0/24`).
- Enter the peer's 44-character Base64 **Peer PubKey**.
- Select or enter the path to your **Private Key** file (`.key`).
- Choose the driver (`Auto (WG / Mock)`, `Mock Local Lab`, or `Windows WireGuard`) and click **Connect**.

To inspect live interface state on Windows, run `wg.exe show` from an **Administrator** PowerShell prompt while connected.

---

## Local WSL2 Docker Lab Workflow

1. Start the lab container from WSL2 inside `/mnt/c/Users/30697/PycharmProjects/kerlyx/lab`:
   ```bash
   docker compose up -d
   docker compose ps
   ```
2. Generate a client keypair and register the client public key as a peer on the container's WireGuard interface (`wg0`), then save the client private key to `%USERPROFILE%\.kerlyx\keys\kerlyx-client.key` on Windows.
3. Connect from Kerlyx using `WindowsWireGuardDriver` and verify peer state on both sides (`wg.exe show` on Windows as Administrator and `docker exec kerlyx-wg-lab wg show` in WSL2).

---

## Running Tests

Run the unit test suite using `pytest` from the project root:

```powershell
.\.venv\Scripts\python.exe -m pytest
```

---

## Troubleshooting

- **`Permission denied` on `wg.exe show`:** Run the PowerShell window **as Administrator**—Windows restricts querying/managing active WireGuard tunnel interfaces to elevated sessions.
- **Key validation error (`expected a 44-character base64 string encoding 32 bytes`):** Ensure the `.key` file contains only a single valid 44-character Base64 WireGuard key with no leading/trailing text, formatting, or corrupted bytes.
- **Driver falls back or fails in real mode:** Confirm WireGuard for Windows is installed, your terminal is running as Administrator, and `Windows WireGuard` is selected.
- **Execution policy error on `Activate.ps1`:** Use `.\.venv\Scripts\python.exe -m kerlyx` directly or bypass the policy for the current process (`Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`).

---

## Security & Repository Hygiene

- **Never commit private keys or secrets:** Keep private key files (`*.key`, `*.priv`), local runtime artifacts, virtual environments (`.venv/`), and local container state (`lab/wg-config/`) out of version control via `.gitignore`.
- **Least privilege:** Only elevate to Administrator when testing or operating real system network interfaces with `WindowsWireGuardDriver`.

---

## License

Add your preferred license (for example, MIT) in a `LICENSE` file if you plan to distribute or open-source this repository.
