# TERRENE Open Telemetry & Stem Pack Specification (v0.1)

## 1. Normalized `TelemetryFrame` (Adapter -> Context Brain)

Any vehicle OBD adapter, phone IMU bridge, or sim-racing adapter emits this flat JSON object at 2–20 Hz:

```json
{
  "timestamp_ms": 1735412000000,
  "rpm": 3420,
  "redline_rpm": 6200,
  "speed_mph": 46.5,
  "throttle_pct": 48.0,
  "engine_load_pct": 71.0,
  "gear": 3,
  "drive_mode": "4H",
  "locker_engaged": true,
  "pitch_deg": 7.2,
  "roll_deg": -3.4,
  "g_lat": 0.22,
  "g_lon": 0.15,
  "imu_z_rms": 0.34,
  "wheel_slip_pct": 2.4,
  "surface_hint": "dirt",
  "altitude_ft": 3880,
  "sun_elev_deg": 12.5
}
```

- `imu_z_rms`: High-pass filtered vertical accelerometer RMS (g). Smooth asphalt is typically `0.02–0.07`; gravel or washboard dirt is typically `0.18–0.65`.
- `surface_hint`: Optional map/external hint (`"asphalt"`, `"dirt"`, `"gravel"`, `"rock"`, `"unknown"`).

## 2. `DrivingContext` (Context Brain -> Audio & Visual Engine)

```json
{
  "mode": "BAJA_SEND",
  "pending_mode": null,
  "surface": "dirt",
  "intensity": 0.78,
  "tension": 0.42,
  "filter_hz": 14500,
  "tempo_scale": 1.0112,
  "stems": {
    "liquid_other": 0.0,
    "liquid_bass": 0.0,
    "liquid_drums": 0.0,
    "overland_other": 0.25,
    "overland_bass": 0.0,
    "overland_drums": 0.12,
    "baja_other": 0.95,
    "baja_bass": 1.0,
    "baja_drums": 1.0
  },
  "palette": "baja"
}
```

- **Bass Exclusion Rule**: Only one bass stem (`liquid_bass`, `overland_bass`, or `baja_bass`) holds dominant gain at any bar boundary so low-end sub frequencies never phase-cancel or muddy.

## 3. `StemPackManifest` (`pack.json`)

```json
{
  "pack_id": "demo-dnb-174",
  "title": "Demo Pulse — Procedural Adaptive Pack",
  "bpm": 174.0,
  "key": "F minor",
  "bars": 16,
  "loop_seconds": 22.068957,
  "loop_samples": 973241,
  "pad_seconds": 0.5,
  "sample_rate": 44100,
  "version": 3,
  "generator": "ACE Music V1 Flash",
  "tiers": {
    "liquid":   { "drums": "liquid_drums.m4a",   "bass": "liquid_bass.m4a",   "other": "liquid_other.m4a" },
    "overland": { "drums": "overland_drums.m4a", "bass": "overland_bass.m4a", "other": "overland_other.m4a" },
    "baja":     { "drums": "baja_drums.m4a",     "bass": "baja_bass.m4a",     "other": "baja_other.m4a" }
  }
}
```

- `pad_seconds`: Optional symmetrical pre-roll and post-roll wrap padding (`> 0`) prepended from the loop's tail and appended from the loop's head before lossy encoding. When present, the WebAudio engine sets `loopStart = pad_seconds` and `loopEnd = pad_seconds + loop_seconds`, guaranteeing 100% gapless, click-free looping even with AAC priming delay.
