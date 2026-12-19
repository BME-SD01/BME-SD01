# ECG-Driven Interactive Heart Simulator

**MSOE BME Senior Design — Group 1**

The ECG Simulator is a standalone benchtop cardiac and pharmacological simulator for nursing and ACLS skills-lab training. An instructor triggers target arrhythmias over Bluetooth LE, a student administers barcode-labeled aqueous IV medications through a wearable forearm sleeve, and a Raspberry Pi 4 updates a real-time 250 Hz pharmacokinetic/pharmacodynamic (PK/PD) and clinical state-machine engine driving a 1080p Lead II ECG display (~30 fps).

> **Full Architecture & Deep-Dive Code Guide:** 
[ECG Simulator — Software Architecture & Code Guide](https://msoe365.sharepoint.com/:w:/s/BMESeniorDesignGroup01-Community-BMESeniorDesignGroup01Students/cQqPuSFfw5XbSYi0BxMXqNGtEgUBTz8VJUB0ilMPl2ybycI0Iw)  
> *(Note: Make sure you have MSOE/team viewer access to the Word Document if the link prompts for permission.)*

---

## Current System Architecture

* **Base Station Compute:** Raspberry Pi 4 Model B (4 GB) running **Raspberry Pi OS (64-bit, Debian Trixie, `arm64`/`aarch64`)** — runs the 250 Hz Python simulation engine, polls hardware inputs, and drives the HDMI monitor directly via **HDMI0**.
* **Wireless Instructor Remote:** ESP32-WROOM-32 DevKit (`AITRIP CP2102`, 3-pack) communicating over **Bluetooth 5.0 LE (GATT)** *(2-byte command packet; firmware pending)*.
* **IV Drug Identification:** Planned wired USB 1D/2D HID barcode scanner (Code-128 / QR syringe labels).
* **Flow Sensing:** **DIGITEN `FL-S401AZJ`** (0.3–6.0 L/min) and **uxcell `B07W7VL7QB`** (0.05–0.8 L/min) inline Hall-effect pulse flowmeters are currently in stock. Older design notes also reference the conditional **Sensirion `SLF3S-0600F`** I²C thermal micro-flow sensor (`0x08`, 3.3 V only)—confirm which sensor passes bench verification before writing hardware driver code.
* **Display:** 1080p @ 60 Hz HDMI monitor (`PyQt6` clinical Lead II ECG monitor, rolling 4.0 s window, `-1.8` to `+2.5 mV`).

> **Why not the Mbed template?** Early drafts used an STM32 NUCLEO-L476RG (ARM Mbed). Because the current design uses a Raspberry Pi 4 (Python) and ESP32-WROOM-32 (PlatformIO Arduino/ESP-IDF), this repo was initialized as a clean repository rather than from `DevonLantagne/mbed-pio-template`.

---

## Repository Structure

```text
bme-senior-design-01/               # Repo root (GitHub: bme-sd01/bme-sd01)
├── .gitignore                      # Ignores .venv/, __pycache__/, .pio/, secrets, OS files
├── .gitattributes                  # Enforces LF line endings on .py and .sh files
├── requirements.txt                # Shared Python dependencies
├── README.md                       # You are here
├── .venv/                          # LOCAL ONLY virtual environment (do NOT commit or edit)
└── pi_base_station/                # Raspberry Pi 4 Python application
    ├── main.py                     # ENTRY POINT — the only file you run
    ├── ecg_engine.py               # PK/PD model, clinical FSM, waveform synthesizer
    ├── sensors.py                  # Background producer thread (--mock or future hardware)
    ├── gui.py                      # PyQt6 Lead II ECG monitor + ConsoleECGDisplay
    └── test_pi_setup.py            # Environment, arch, .venv, and 50 Hz jitter smoke test

Planned additions:
├── esp32_firmware/remote_ble/      # PlatformIO project for ESP32-WROOM-32 BLE remote
├── hardware/                       # Wiring diagrams, pinouts, enclosure STLs
└── docs/                           # Reference documentation
```

### How the 4 Python Files Work Together

| File | Role | Notes |
| :--- | :--- | :--- |
| **`main.py`** | Coordinator & **only file you run** | Runs Qt's 33 ms (~30 fps) loop with a fixed `dt = 0.004 s` (250 Hz) accumulator |
| **`ecg_engine.py`** | Pure math & physiology | 4-drug PK clearance, multi-stage clinical FSM, Hill-equation PD, waveform synthesis (no hardware/GUI imports) |
| **`sensors.py`** | Background input thread | Emits `SensorEvent` objects into a thread-safe `queue.Queue` (`--mock` demo script today; hardware loops later) |
| **`gui.py`** | Display layer | Rolling 4.0 s `PyQt6` `QPainter` Lead II monitor, mock remote + **Pause/Reset**, drug sliders, and `--headless` console view |

---

## Quick Start

### Option A: Laptop Setup (Windows / macOS / Linux — No Pi Hardware Needed)

1. **Install prerequisites:** Git, Python 3.11+, and VS Code with the **Python** (`ms-python.python`) and **Remote - SSH** (`ms-vscode-remote.remote-ssh`) extensions. *(Also install **PlatformIO IDE** `platformio.platformio-ide` once `esp32_firmware/remote_ble/` is added; **GitLens** `eamodio.gitlens` is optional.)*
2. **Clone the repository:**
   ```bash
   git clone [https://github.com/bme-sd01/bme-sd01.git](https://github.com/bme-sd01/bme-sd01.git)
   cd bme-sd01
   ```
3. **Create a local virtual environment (`.venv`) and install dependencies:**
   ```bash
   # Windows (PowerShell)
   python -m venv .venv
   .venv\Scripts\Activate.ps1

   # macOS / Linux
   python3 -m venv .venv
   source .venv/bin/activate

   python -m pip install --upgrade pip
   pip install -r requirements.txt
   ```
   *(If `requirements.txt` includes `smbus2` without `; sys_platform == "linux"`, Windows/macOS teammates can install `numpy scipy matplotlib PyQt6 bleak` directly.)*
4. **Launch the GUI locally:**
   ```bash
   python pi_base_station/main.py
   ```

### Option B: Raspberry Pi 4 Setup (64-bit OS Required)

* **OS Requirement:** Must run **Raspberry Pi OS (64-bit)**. Modern VS Code Remote-SSH (`1.123+`) dropped prebuilt servers for 32-bit ARM Linux and will hang on `Downloading VS Code Server...`. Confirm with:
  ```bash
  dpkg --print-architecture   # Should print: arm64
  ```
* **Clone or sync on the Pi** (existing bench unit path: `~/bme-senior-design-01`, user `bmesd01`):
  ```bash
  cd ~/bme-senior-design-01
  git pull origin main
  source .venv/bin/activate
  ```
* **Install Python packages (with ARM64 `PyQt6` fallback):**
  ```bash
  python -m pip install --upgrade pip
  python -m pip install numpy scipy matplotlib PyQt6 bleak smbus2
  ```
  If `pip` stalls building `PyQt6` from source on ARM64, install the OS packages instead and recreate `.venv` with `--system-site-packages` (your code in `pi_base_station/` stays untouched):
  ```bash
  deactivate
  sudo apt update && sudo apt install -y python3-pyqt6 python3-numpy python3-scipy python3-matplotlib libxcb-cursor0
  rm -rf .venv
  python3 -m venv --system-site-packages .venv
  source .venv/bin/activate
  python -m pip install bleak smbus2
  ```
* **Verify all 6 imports:**
  ```bash
  python -c "import numpy, scipy, matplotlib, PyQt6.QtWidgets, bleak, smbus2; print('All 6 libraries imported OK!')"
  ```

---

## Run Commands

Run all commands from the repository root with `(.venv)` active:

| Mode | Command |
| :--- | :--- |
| Interactive GUI on Pi HDMI0 (manual controls) | `DISPLAY=:0 python pi_base_station/main.py` |
| Fullscreen HDMI kiosk mode | `DISPLAY=:0 python pi_base_station/main.py --fullscreen` |
| Wayland / Qt platform fallback | `DISPLAY=:0 QT_QPA_PLATFORM=xcb python pi_base_station/main.py` |
| GUI with 13 s scripted demo on launch | `DISPLAY=:0 python pi_base_station/main.py --mock` |
| SSH terminal preview (no monitor attached) | `python pi_base_station/main.py --mock --headless` |
| Environment & 50 Hz loop jitter check | `python pi_base_station/test_pi_setup.py` |

*(On a laptop with a display, drop the `DISPLAY=:0` prefix.)*

---

## Git Workflow & Team Conventions

1. **Always pull `main` and work on a feature branch** (do not push feature work directly to `main`):
   ```bash
   git checkout main
   git pull origin main
   git checkout -b feature/<short-description>
   ```
2. **Stage, commit, and open a Pull Request** via VS Code's Source Control sidebar (`Ctrl+Shift+G`). Have one teammate review before merging.
3. **Sync changes to the Pi:**
   ```bash
   cd ~/bme-senior-design-01
   git pull origin main
   ```
4. **Update `requirements.txt`** whenever adding or removing Python packages, and re-run `pip install -r requirements.txt` on other machines after pulling.
5. **Repo hygiene rules:**
   * **Never commit `.venv/`, `__pycache__/`, `.pio/`, or local secrets.** Each machine builds its own `.venv/`.
   * **Do not edit `.venv/.gitignore`**—only edit the root `.gitignore`.
   * **Treat the Pi microSD card as a workbench, not a backup:** commit and push working changes before shutting down.
   * **Safe Pi shutdown:** Never yank USB-C power while running. Run `sudo shutdown -h now` (or shut down from the desktop menu), wait ~10–15 s for the green LED to stop blinking, then unplug.
   * **Monitor tip:** Always plug the Micro-HDMI cable into **HDMI0** (the port closest to USB-C).

---

## Known Items Before Live Hardware Integration

* **Confirm Flow Sensor Choice:** Align `sensors.py::_run_hardware()` with whichever sensor passes bench verification (in-stock Hall-effect pulse meters vs. conditional `SLF3S-0600F` I²C sensor).
* **Fix `Reset Sim` for Live Hardware:** `handle_reset_sim()` in `main.py` currently calls `sensors.stop()` to halt the `--mock` script; split or restart the thread before enabling live sensors.
* **Pause Queue Behavior:** `Pause` currently stops consuming `event_queue` without stopping producers—drop or ignore hardware flow events while paused.
* **Flow Unit Conversion:** `ecg_engine.py::_update_pk()` currently expects target steady-state concentration (`C_ss`), not raw `µL/min` or `mL/min`. Add the physical scaling conversion in the sensor bridge before calling `set_infusion_rate()`.
* **Minor Cleanup:** `ecg_engine.py`'s docstring mentions "20-substate," whereas the dictionaries define 21 substates (16 periodic + 3 VFib + 2 flatline).

## Before Merging Any PR

* Runs cleanly on a laptop without Pi hardware attached (`python pi_base_station/main.py`).
* **NSR → TACHY** steps through `MILD_TACHY` → `MOD_TACHY` → `SEVERE_TACHY` (~13 s).
* **NSR → VTACH + Adenosine** climbs to `SUSTAINED_VT` (~24 s), triggers transient AV-block flatline (~4 s) on **Push 6 mg Bolus**, recovers through `RESTORING_NSR`, and re-highlights **NSR**.
* **Pause / Resume** freezes waveform, HR, and drugs without jumping on resume; **Reset Sim** clears canvas, zeros drugs, unpauses, and resets to **NSR** at `75 bpm`.
* `git status` confirms `.venv/`, `__pycache__/`, and `.pio/` are not staged.