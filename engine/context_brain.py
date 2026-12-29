#!/usr/bin/env python3
"""
TERRENE Context Brain — Translates raw vehicle/sim telemetry into smooth DrivingContext
with anti-whiplash Macro Mode hysteresis, IMU washboard dirt detection, and Micro Intensity.
"""
import time
from dataclasses import dataclass, field


MODES = ("CAMP_IDLE", "HIGHWAY_CRUISE", "DIRT_OVERLAND", "BAJA_SEND", "ROCK_CRAWL")


@dataclass
class ContextBrain:
    dwell_seconds: float = 8.0
    current_mode: str = "CAMP_IDLE"
    candidate_mode: str = "CAMP_IDLE"
    candidate_since: float = field(default_factory=time.monotonic)
    intensity_smooth: float = 0.0
    tension_smooth: float = 0.0
    surface: str = "asphalt"

    def detect_surface(self, frame: dict) -> str:
        hint = (frame.get("surface_hint") or "").lower()
        dm = (frame.get("drive_mode") or "2H").upper()
        z_rms = float(frame.get("imu_z_rms") or 0.0)
        pitch = abs(float(frame.get("pitch_deg") or 0.0))
        roll = abs(float(frame.get("roll_deg") or 0.0))

        if dm == "4L" or hint == "rock" or (pitch >= 11.0 and float(frame.get("speed_mph") or 0.0) < 12.0):
            return "rock"
        if dm in ("4H", "4A") or hint in ("dirt", "gravel", "track", "sand") or z_rms >= 0.16 or roll >= 7.0:
            return "dirt"
        return "asphalt"

    def classify_raw_mode(self, frame: dict, surface: str) -> str:
        rpm = float(frame.get("rpm") or 0.0)
        mph = float(frame.get("speed_mph") or 0.0)
        load = float(frame.get("engine_load_pct") or 0.0)
        thr = float(frame.get("throttle_pct") or 0.0)
        dm = (frame.get("drive_mode") or "2H").upper()
        locked = bool(frame.get("locker_engaged"))
        pitch = abs(float(frame.get("pitch_deg") or 0.0))
        roll = abs(float(frame.get("roll_deg") or 0.0))

        if rpm < 300 or (mph < 0.8 and thr < 18.0 and dm == "2H"):
            return "CAMP_IDLE"
        if dm == "4L" or (locked and mph < 14.0) or (surface == "rock" and mph < 15.0 and max(pitch, roll) >= 9.0):
            return "ROCK_CRAWL"
        if (surface == "dirt" and (rpm >= 3100 or load >= 65.0 or mph >= 35.0)) or (rpm >= 4000 and thr >= 55.0):
            return "BAJA_SEND"
        if surface == "dirt" or dm in ("4H", "4A"):
            return "DIRT_OVERLAND"
        return "HIGHWAY_CRUISE"

    def update(self, frame: dict, now: float | None = None, instant_switch: bool = False) -> dict:
        t = time.monotonic() if now is None else now
        self.surface = self.detect_surface(frame)
        raw_mode = self.classify_raw_mode(frame, self.surface)

        if instant_switch:
            self.current_mode = raw_mode
            self.candidate_mode = raw_mode
            self.candidate_since = t
        elif raw_mode != self.candidate_mode:
            self.candidate_mode = raw_mode
            self.candidate_since = t
        elif raw_mode != self.current_mode:
            # Fast-path escalation into BAJA_SEND or ROCK_CRAWL (2.5s), gentler de-escalation (dwell_seconds)
            need = 2.5 if raw_mode in ("BAJA_SEND", "ROCK_CRAWL") else self.dwell_seconds
            if (t - self.candidate_since) >= need:
                self.current_mode = raw_mode

        rpm = float(frame.get("rpm") or 0.0)
        redline = max(float(frame.get("redline_rpm") or 6200.0), 1000.0)
        load = float(frame.get("engine_load_pct") or 0.0) / 100.0
        thr = float(frame.get("throttle_pct") or 0.0) / 100.0
        slip = min(1.0, float(frame.get("wheel_slip_pct") or 0.0) / 12.0)
        g_mag = min(1.0, (abs(float(frame.get("g_lat") or 0.0)) + abs(float(frame.get("g_lon") or 0.0))) / 0.8)
        pitch_roll = min(1.0, max(abs(float(frame.get("pitch_deg") or 0.0)), abs(float(frame.get("roll_deg") or 0.0))) / 20.0)

        raw_int = min(1.0, max(0.0, 0.42 * (rpm / redline) + 0.28 * load + 0.18 * thr + 0.12 * g_mag))
        raw_ten = min(1.0, max(0.0, 0.55 * pitch_roll + 0.30 * slip + (0.25 if frame.get("locker_engaged") else 0.0)))

        self.intensity_smooth = self.intensity_smooth * 0.72 + raw_int * 0.28
        self.tension_smooth = self.tension_smooth * 0.78 + raw_ten * 0.22

        stems, filter_hz, palette = self._mix_targets(self.current_mode, self.intensity_smooth, self.tension_smooth)
        return {
            "mode": self.current_mode,
            "pending_mode": self.candidate_mode if self.candidate_mode != self.current_mode else None,
            "surface": self.surface,
            "intensity": round(self.intensity_smooth, 3),
            "tension": round(self.tension_smooth, 3),
            "filter_hz": round(filter_hz, 0),
            "tempo_scale": round(0.98 + 0.04 * self.intensity_smooth, 4),
            "stems": stems,
            "palette": palette,
        }

    def _mix_targets(self, mode: str, intensity: float, tension: float):
        if mode == "CAMP_IDLE":
            return (
                {"liquid_other": 0.92, "liquid_bass": 0.45, "liquid_drums": 0.0,
                 "overland_other": 0.22, "overland_bass": 0.0, "overland_drums": 0.0,
                 "baja_other": 0.0, "baja_bass": 0.0, "baja_drums": 0.0},
                1350.0 + intensity * 1800.0,
                "camp",
            )
        if mode == "HIGHWAY_CRUISE":
            return (
                {"liquid_other": 0.95, "liquid_bass": 0.92, "liquid_drums": 0.78 + 0.22 * intensity,
                 "overland_other": 0.0, "overland_bass": 0.0, "overland_drums": 0.0,
                 "baja_other": 0.0, "baja_bass": 0.0, "baja_drums": 0.0},
                7500.0 + intensity * 10500.0,
                "highway",
            )
        if mode == "DIRT_OVERLAND":
            return (
                {"liquid_other": 0.30, "liquid_bass": 0.0, "liquid_drums": 0.0,
                 "overland_other": 0.88, "overland_bass": 0.95, "overland_drums": 0.85 + 0.15 * intensity,
                 "baja_other": 0.0, "baja_bass": 0.0, "baja_drums": 0.18 * intensity},
                8500.0 + intensity * 10500.0,
                "overland",
            )
        if mode == "ROCK_CRAWL":
            return (
                {"liquid_other": 0.15, "liquid_bass": 0.0, "liquid_drums": 0.0,
                 "overland_other": 0.92, "overland_bass": 0.96, "overland_drums": 0.34 + 0.25 * tension,
                 "baja_other": 0.30 * tension, "baja_bass": 0.0, "baja_drums": 0.0},
                2600.0 + tension * 4200.0,
                "crawl",
            )
        # BAJA_SEND
        return (
            {"liquid_other": 0.0, "liquid_bass": 0.0, "liquid_drums": 0.0,
             "overland_other": 0.25, "overland_bass": 0.0, "overland_drums": 0.12,
             "baja_other": 0.95, "baja_bass": 1.0, "baja_drums": 1.0},
            14000.0 + intensity * 6000.0,
            "baja",
        )


if __name__ == "__main__":
    brain = ContextBrain(dwell_seconds=3.0)
    tests = [
        ("Idle", {"rpm": 0, "speed_mph": 0, "drive_mode": "2H"}),
        ("Highway", {"rpm": 1950, "speed_mph": 68, "engine_load_pct": 42, "throttle_pct": 22, "drive_mode": "2H", "imu_z_rms": 0.04}),
        ("Hit Dirt", {"rpm": 2400, "speed_mph": 28, "engine_load_pct": 48, "throttle_pct": 30, "drive_mode": "4H", "imu_z_rms": 0.31}),
        ("Baja Send", {"rpm": 4600, "speed_mph": 54, "engine_load_pct": 84, "throttle_pct": 78, "drive_mode": "4H", "imu_z_rms": 0.48, "g_lat": 0.4}),
        ("4L Rock", {"rpm": 1150, "speed_mph": 4.0, "engine_load_pct": 52, "drive_mode": "4L", "locker_engaged": True, "pitch_deg": 16.5, "roll_deg": -8.2}),
    ]
    for name, f in tests:
        ctx = brain.update(f, instant_switch=True)
        print(f"{name:10s} -> mode={ctx['mode']:14s} surface={ctx['surface']:7s} int={ctx['intensity']:.2f} lpf={ctx['filter_hz']:.0f}Hz")
