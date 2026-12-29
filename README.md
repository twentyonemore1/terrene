# TERRENE — Terrain & Telemetry Adaptive Soundtrack Engine

**TERRENE** is an open-source adaptive music and 3D visualization engine that turns live vehicle or sim-racing telemetry into a continuously morphing, beat-locked soundtrack and topographic cockpit visualizer.

Originally built for an off-road truck running a vertical Android head unit and USB OBD-II hub, TERRENE is designed to be hardware-agnostic, 100% offline-capable in remote backcountry, and playable on any PC via interactive controls or sim-racing UDP telemetry.

## Why Hybrid Stems Instead of Pure Real-Time Diffusion?

Local generative music models (such as ACE Music V1 Flash) produce high-fidelity 48 kHz music, but cannot pivot cleanly on a 500 ms throttle stomp — first-audio latency is measured in seconds, and cellular or satellite uplinks drop in canyons.

TERRENE borrows AAA game-audio architecture and pairs it with an optional async local AI stem composer:

1. **Context Brain (`engine/context_brain.py`)**: Translates normalized telemetry (RPM, MPH, engine load, throttle, 4WD/e-locker state, IMU pitch/roll, and **high-frequency Z-axis washboard vibration**) into a hysteresis-smoothed **Macro Mode** (`CAMP_IDLE`, `HIGHWAY_CRUISE`, `DIRT_OVERLAND`, `BAJA_SEND`, `ROCK_CRAWL`) plus continuous **Micro Intensity (`0.0–1.0`)**.
2. **Beat-Locked 9-Stem WebAudio Engine (`web/index.html`)**: Runs locally at 0 ms latency (100% offline) across synchronized 3-tier x 3-stem loops (`drums`, `bass`, `other`) locked to a shared BPM grid and harmonic key. Transitions snap to bar boundaries with equal-power crossfades and strict **bass exclusion** (never layering two competing sub-bass lines), while micro-intensity drives a master low-pass filter and transient energy. Includes wrap-padded `loopStart`/`loopEnd` playback for gapless looping across iOS Safari, Android WebView, and desktop browsers.
3. **Offline Stem Pack Builder (`composer/pack_builder.py`)**: Measures each source track's local BPM, locks all tiers to an exact shared BPM via `ffmpeg` `librubberband`, wraps every loop with pre/post-roll audio before CPU-only Demucs separation (eliminating bar-1/bar-16 neural edge fades), and exports wrap-padded `.m4a` stems with a `pack.json` manifest.
4. **Fail-Closed Yield Gate (`composer/yield_gate.py`)**: Optional guard for shared home-lab servers that checks free GPU VRAM/utilization, available host RAM, optional ComfyUI queues, and optional custom busy-hook commands before any background music generation runs.
5. **Fused Audio + Telemetry 3D Topographic Visualizer**: Renders a 60 fps 3D ridge landscape whose forward speed follows MPH, tilt follows IMU pitch/roll, terrain amplitude reacts to 20–80 Hz sub-bass FFT, and accent glow tracks engine load and driving mode.

## Quickstart (Try in 60 Seconds on Any PC)

No copyrighted audio files are bundled in this repo. Generate a synthetic F-minor 174 BPM procedural demo stem pack (pure Python stdlib — zero dependencies) and launch the browser cockpit:

```bash
python3 scripts/make_demo_pack.py --out-dir web/packs/demo-dnb-174
python3 -m http.server 8080 --directory web
```

Open `http://127.0.0.1:8080/` in your browser, click **START ADAPTIVE SOUNDTRACK**, and tap **AUTO JOURNEY** or switch between `CAMP`, `HIGHWAY`, `DIRT`, `BAJA`, and `CRAWL` presets (or drag the live RPM / MPH / Dirt Z-RMS / Pitch / Roll sliders).

## Build Your Own Real Music Stem Pack

Feed any three harmonically compatible tracks (e.g., generated locally with ACE Music V1 Flash or your own royalty-free recordings) into `pack_builder.py` (requires `ffmpeg` with `librubberband`, `demucs`, `numpy`, and `scipy`):

```bash
python3 composer/pack_builder.py \
  --liquid track_ambient.flac \
  --overland track_driving.flac \
  --baja track_intense.flac \
  --bpm 174.0 --bars 16 \
  --out-dir web/packs/my-pack
```

Load your pack in the browser via `http://127.0.0.1:8080/?pack=packs/my-pack/pack.json`.

## Live Telemetry Adapters

- **Sim Racing (BeamNG.drive / Live for Speed / Forza OutGauge UDP)**:
  ```bash
  python3 engine/adapters/sim_udp_adapter.py --port 4444
  ```
- **In-Vehicle OBD-II Hub (SSE)**:
  Connects directly to an SSE telemetry server such as `fyt-obd-deck` (`http://127.0.0.1:8765/api/stream`):
  ```bash
  python3 engine/adapters/obd_hub_adapter.py --url http://127.0.0.1:8765/api/stream
  ```
  When `web/` is served at `/terrene/` alongside `fyt-obd-deck` on `127.0.0.1:8765`, `web/index.html` automatically binds to `/api/stream` and optional native Android `DeckSensors` IMU callbacks.

## Repository Layout

- `SPEC.md` — Open JSON schemas (`TelemetryFrame`, `DrivingContext`, `StemPackManifest`)
- `engine/context_brain.py` — Reference Driving Context state machine & Z-axis washboard detector
- `engine/adapters/obd_hub_adapter.py` — Local OBD-II SSE hub adapter
- `engine/adapters/sim_udp_adapter.py` — OutGauge UDP sim-racing adapter
- `composer/yield_gate.py` — Fail-closed GPU/RAM/queue/hook resource gate
- `composer/pack_builder.py` — Tempo-locked, wrap-padded Demucs 9-stem packer
- `composer/ace_composer_worker.py` — Example priority-gated ACE Music V1 Flash worker
- `scripts/make_demo_pack.py` — Zero-dependency procedural demo pack synthesizer
- `web/index.html` — Standalone responsive WebAudio + 3D topographic visualizer

## Licensing & Credits

- TERRENE source code: Apache-2.0 (see `LICENSE`).
- Optional local generative music backend designed for [ACE Music V1 Flash](https://acemusic.ai).
