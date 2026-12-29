#!/usr/bin/env python3
"""
TERRENE Sim Racing OutGauge UDP Adapter (BeamNG.drive / Live for Speed / Forza).

Allows developers without a vehicle head unit to drive TERRENE live on a PC in minutes.
Listens on UDP 4444 (BeamNG OutGauge default), normalizes to TERRENE TelemetryFrame JSON,
and outputs DrivingContext in real time.
"""
import argparse
import json
import socket
import struct
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from context_brain import ContextBrain

# Standard OutGauge packet (92 bytes): time(I), car(4s), flags(H), gear(B), plid(B),
# speed_ms(f), rpm(f), turbo(f), engTemp(f), fuel(f), oilPress(f), oilTemp(f),
# dashLights(I), showLights(I), throttle(f), brake(f), clutch(f)
OUTGAUGE_FMT = "<I4sHBBfffffffIIfff"
OUTGAUGE_SIZE = struct.calcsize(OUTGAUGE_FMT)


def decode_outgauge(pkt: bytes) -> dict | None:
    if len(pkt) < OUTGAUGE_SIZE:
        return None
    fields = struct.unpack(OUTGAUGE_FMT, pkt[:OUTGAUGE_SIZE])
    speed_ms, rpm, throttle = fields[5], fields[6], fields[14]
    gear_raw = fields[3]
    gear = max(0, gear_raw - 1)  # OutGauge: 0=R, 1=N, 2=1st...
    return {
        "timestamp_ms": int(time.time() * 1000),
        "rpm": round(rpm, 1),
        "redline_rpm": 6500.0,
        "speed_mph": round(speed_ms * 2.23694, 1),
        "throttle_pct": round(throttle * 100.0, 1),
        "engine_load_pct": round(min(100.0, throttle * 85.0 + (rpm / 6500.0) * 15.0), 1),
        "gear": gear,
        "drive_mode": "2H",
        "surface_hint": "unknown",
    }


def main():
    ap = argparse.ArgumentParser(description="TERRENE OutGauge UDP Sim Adapter")
    ap.add_argument("--bind", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=4444)
    args = ap.parse_args()

    brain = ContextBrain()
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((args.bind, args.port))
    print(f"TERRENE Sim Adapter listening on UDP {args.bind}:{args.port} (BeamNG OutGauge)...", flush=True)
    while True:
        pkt, _ = sock.recvfrom(512)
        frame = decode_outgauge(pkt)
        if frame:
            ctx = brain.update(frame)
            print(json.dumps({"frame": frame, "context": ctx}), flush=True)


if __name__ == "__main__":
    main()
