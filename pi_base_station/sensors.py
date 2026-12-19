# sensors.py
# Ethan Rudman (e.rudman2005@gmail.com - rudmane)
# Last Updated: 12/18/2026
# Hardware input layer
# NEEDS TO BE OVERHAULED WHEN GET ACTUAL SENSOR

"""Hardware input layer (scripted events in --mock mode; Pi sensors later)."""
import queue
import threading
import time
from dataclasses import dataclass


@dataclass
class SensorEvent:
    kind: str       # "rhythm", "bolus", or "flow"
    name: str       # e.g., "VTACH", "adenosine", "epinephrine"
    value: float = 0.0


class SensorManager:
    def __init__(self, event_queue: queue.Queue[SensorEvent], mock: bool = True) -> None:
        self.event_queue = event_queue
        self.mock = mock
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        target = self._run_mock if self.mock else self._run_hardware
        self._thread = threading.Thread(target=target, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=1.0)

    def _run_mock(self) -> None:
        # Scripted events so you can watch all 4 files interact without hardware
        script = [
            (2.0, SensorEvent(kind="rhythm", name="TACHY")),
            (5.0, SensorEvent(kind="bolus", name="adenosine", value=12.0)),
            (10.0, SensorEvent(kind="rhythm", name="VTACH")),
            (13.0, SensorEvent(kind="bolus", name="epinephrine", value=15.0)),
        ]
        start_t = time.perf_counter()
        for delay_s, event in script:
            wait_s = delay_s - (time.perf_counter() - start_t)
            if wait_s > 0 and self._stop_event.wait(wait_s):
                return
            if self._stop_event.is_set():
                return
            self.event_queue.put(event)

    def _run_hardware(self) -> None:
        # Future Pi 4 hardware loops go here:
        # - SLF3S-0600F flow sensor over I2C (0x08, 50 Hz) via smbus2
        # - ESP32-WROOM-32 remote rhythm triggers over BLE via bleak
        # - USB HID barcode scanner input
        while not self._stop_event.is_set():
            self._stop_event.wait(0.02)