# main.py
# Ethan Rudman (e.rudman2005@gmail.com - rudmane)
# Last Updated: 12/18/2026
# Main logic loop that connects sensors.py, ecg_engine.py, and gui.py

"""Entry point connecting sensors.py, ecg_engine.py, and gui.py."""
from __future__ import annotations

import argparse
import queue
import signal
import sys
import time

from ecg_engine import ECGEngine
from gui import ConsoleECGDisplay
from sensors import SensorEvent, SensorManager


def apply_event(engine: ECGEngine, event: SensorEvent) -> None:
    if event.kind == "rhythm":
        engine.set_rhythm(event.name)
    elif event.kind == "bolus":
        engine.add_bolus(event.name, event.value)
    elif event.kind == "flow":
        engine.set_infusion_rate(event.name, event.value)
    elif event.kind == "reset":
        engine.reset_drugs()


def clear_queue(event_queue: queue.Queue[SensorEvent]) -> None:
    while True:
        try:
            event_queue.get_nowait()
        except queue.Empty:
            break


def drain_events(event_queue: queue.Queue[SensorEvent], engine: ECGEngine) -> None:
    while True:
        try:
            event = event_queue.get_nowait()
        except queue.Empty:
            break
        apply_event(engine, event)


def run_headless(
    engine: ECGEngine,
    event_queue: queue.Queue[SensorEvent],
    sensors: SensorManager,
) -> None:
    display = ConsoleECGDisplay()
    tick_s = engine.dt
    render_every = 25
    sample_count = 0
    t_prev = time.perf_counter()
    next_tick = t_prev + tick_s

    print("Running headless console preview. Press Ctrl+C to stop.")
    try:
        while True:
            drain_events(event_queue, engine)
            t_now = time.perf_counter()
            dt = min(t_now - t_prev, 0.05)
            t_prev = t_now
            status = engine.step(dt=dt)

            sample_count += 1
            if sample_count % render_every == 0:
                display.render(status)

            sleep_s = next_tick - time.perf_counter()
            if sleep_s > 0:
                time.sleep(sleep_s)
            next_tick += tick_s
            if next_tick < time.perf_counter() - 0.1:
                next_tick = time.perf_counter() + tick_s
    except KeyboardInterrupt:
        print("\nStopping simulator...")
    finally:
        sensors.stop()


def run_gui(
    engine: ECGEngine,
    event_queue: queue.Queue[SensorEvent],
    sensors: SensorManager,
    fullscreen: bool = False,
) -> None:
    from PyQt6.QtCore import QTimer
    from PyQt6.QtWidgets import QApplication

    from gui import ECGMonitorWindow

    # Allow Ctrl+C in the launching terminal to close the Qt window immediately
    signal.signal(signal.SIGINT, signal.SIG_DFL)

    app = QApplication(sys.argv)
    sim_state = {
        "paused": False,
        "t_prev": time.perf_counter(),
        "accum": 0.0,
    }

    def handle_pause(is_paused: bool) -> None:
        sim_state["paused"] = is_paused
        sim_state["t_prev"] = time.perf_counter()
        window.update_status_labels(engine.snapshot(), paused=is_paused)

    def handle_reset_sim() -> None:
        # Stop any active --mock auto-script so queued demo triggers do not overwrite reset
        sensors.stop()
        clear_queue(event_queue)
        engine.reset()
        sim_state["paused"] = False
        sim_state["t_prev"] = time.perf_counter()
        sim_state["accum"] = 0.0
        window.reset_ui(engine.snapshot())

    window = ECGMonitorWindow(
        fs=engine.fs,
        on_rhythm=lambda r: event_queue.put(SensorEvent(kind="rhythm", name=r)),
        on_bolus=lambda d, amt: event_queue.put(
            SensorEvent(kind="bolus", name=d, value=amt)
        ),
        on_infusion=lambda d, rate: event_queue.put(
            SensorEvent(kind="flow", name=d, value=rate)
        ),
        on_reset_drugs=lambda: event_queue.put(
            SensorEvent(kind="reset", name="all")
        ),
        on_pause_toggle=handle_pause,
        on_reset_sim=handle_reset_sim,
    )

    def tick() -> None:
        t_now = time.perf_counter()
        if sim_state["paused"]:
            sim_state["t_prev"] = t_now
            return

        drain_events(event_queue, engine)
        elapsed = min(t_now - sim_state["t_prev"], 0.05)
        sim_state["t_prev"] = t_now
        sim_state["accum"] += elapsed

        new_samples: list[float] = []
        latest_status = None
        while sim_state["accum"] >= engine.dt:
            latest_status = engine.step(dt=engine.dt)
            new_samples.append(latest_status.ecg_mv)
            sim_state["accum"] -= engine.dt

        if latest_status is not None:
            window.push_samples(new_samples, latest_status, paused=False)

    timer = QTimer()
    timer.timeout.connect(tick)
    timer.start(33)  # ~30 fps display refresh; engine math stays pinned at 250 Hz

    if fullscreen:
        window.showFullScreen()
    else:
        window.show()

    try:
        sys.exit(app.exec())
    finally:
        timer.stop()
        sensors.stop()


def main() -> None:
    parser = argparse.ArgumentParser(description="ECG Simulator Pi 4 Base Station")
    parser.add_argument("--mock", action="store_true", help="Run 13 s scripted demo on launch")
    parser.add_argument(
        "--headless",
        action="store_true",
        help="Use terminal preview instead of the PyQt6 window",
    )
    parser.add_argument(
        "--fullscreen",
        action="store_true",
        help="Launch the PyQt6 monitor fullscreen (for standalone HDMI display)",
    )
    args = parser.parse_args()

    event_queue: queue.Queue[SensorEvent] = queue.Queue()
    engine = ECGEngine(fs=250)
    sensors = SensorManager(event_queue=event_queue, mock=args.mock)
    sensors.start()

    if args.headless:
        run_headless(engine, event_queue, sensors)
    else:
        run_gui(engine, event_queue, sensors, fullscreen=args.fullscreen)


if __name__ == "__main__":
    main()