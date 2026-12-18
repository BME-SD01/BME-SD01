import os
import platform
import statistics
import sys
import time


def main() -> None:
    in_venv = sys.prefix != sys.base_prefix
    print(f"Host       : {platform.node()}")
    print(f"OS / Arch  : {platform.system()} {platform.release()} ({platform.machine()})")
    print(f"Python     : {platform.python_version()}")
    print(f"Executable : {sys.executable}")
    print(f"In .venv   : {in_venv}")
    print(f"User       : {os.getenv('USER', 'unknown')}")

    # Quick 50 Hz (20 ms) loop timing check using the monotonic clock
    target_period = 0.020
    deltas_ms = []
    t_prev = time.perf_counter()
    next_tick = t_prev + target_period
    for _ in range(25):
        sleep_s = next_tick - time.perf_counter()
        if sleep_s > 0:
            time.sleep(sleep_s)
        t_now = time.perf_counter()
        deltas_ms.append((t_now - t_prev) * 1000.0)
        t_prev = t_now
        next_tick += target_period

    print(
        f"50 Hz loop : mean {statistics.mean(deltas_ms):.2f} ms, "
        f"std {statistics.stdev(deltas_ms):.2f} ms "
        f"(min {min(deltas_ms):.2f} / max {max(deltas_ms):.2f} ms)"
    )


if __name__ == "__main__":
    main()