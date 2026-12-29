#!/usr/bin/env python3
"""
TERRENE Adapter for Local OBD-II Telemetry Hubs (e.g., fyt-obd-deck SSE at http://127.0.0.1:8765/api/stream).

Reads live SSE frames, normalizes them into TERRENE TelemetryFrame JSON,
evaluates the ContextBrain state machine, and prints/relays DrivingContext.
"""
import argparse
import json
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from context_brain import ContextBrain


def hub_to_frame(rec: dict, redline_rpm: float = 6200.0) -> dict:
    v = rec.get("vehicle") or {}
    h = rec.get("headunit") or {}
    der = rec.get("derived") or {}
    imu = h.get("imu") or {}
    gps = h.get("gps") or {}
    return {
        "timestamp_ms": int(time.time() * 1000),
        "rpm": v.get("rpm") or 0.0,
        "redline_rpm": redline_rpm,
        "speed_mph": v.get("speed_mph") or 0.0,
        "throttle_pct": v.get("throttle_pct") or 0.0,
        "engine_load_pct": v.get("engine_load_pct") or 0.0,
        "gear": v.get("gear") or 0,
        "drive_mode": v.get("drive_mode") or "2H",
        "locker_engaged": bool(v.get("elocker_engaged")),
        "pitch_deg": imu.get("pitch_deg") or 0.0,
        "roll_deg": imu.get("roll_deg") or 0.0,
        "g_lat": imu.get("g_lat") or 0.0,
        "g_lon": imu.get("g_lon") or 0.0,
        "imu_z_rms": imu.get("z_rms") or 0.0,
        "wheel_slip_pct": der.get("wheel_slip_pct") or 0.0,
        "altitude_ft": (gps.get("altitude") or 0.0) * 3.28084,
        "surface_hint": "unknown",
    }


def main():
    ap = argparse.ArgumentParser(description="TERRENE Local OBD-II SSE Hub Adapter")
    ap.add_argument("--url", default="http://127.0.0.1:8765/api/stream")
    ap.add_argument("--redline-rpm", type=float, default=6200.0)
    args = ap.parse_args()

    brain = ContextBrain()
    print(f"Connecting to OBD Hub SSE at {args.url}...", flush=True)
    with urllib.request.urlopen(args.url, timeout=15) as resp:
        for raw in resp:
            line = raw.decode("utf-8", errors="ignore").strip()
            if not line.startswith("data:"):
                continue
            try:
                rec = json.loads(line[5:].strip())
                frame = hub_to_frame(rec, redline_rpm=args.redline_rpm)
                ctx = brain.update(frame)
                print(json.dumps({
                    "mode": ctx["mode"],
                    "surface": ctx["surface"],
                    "intensity": ctx["intensity"],
                    "filter_hz": ctx["filter_hz"],
                }), flush=True)
            except Exception:
                pass


if __name__ == "__main__":
    main()
