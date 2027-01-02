"""Flush each boundary so a killed worker still identifies its last operation."""
from datetime import datetime, timezone
import time


def mark(event, name, started=None):
    now = time.perf_counter()
    stamp = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
    elapsed = "" if started is None else f" elapsed={now - started:.6f}s"
    print(f"TIMING {stamp} {event} {name}{elapsed}", flush=True)
    return now
