#!/usr/bin/env python3
"""
TERRENE Procedural Demo Stem Pack Generator (Zero Third-Party Dependencies).

Synthesizes a 9-stem (3 tiers x drums/bass/other), 4-bar, 174.0 BPM, F-minor
demo pack with wrap padding (`pad_seconds: 0.25`) using pure Python stdlib so anyone
cloning TERRENE can experience the beat-locked adaptive WebAudio + 3D topo engine
immediately with zero copyrighted audio assets and zero pip installs.

Usage:
  python3 scripts/make_demo_pack.py --out-dir web/packs/demo-dnb-174
"""
import argparse
import array
import json
import math
import random
import wave
from pathlib import Path


def synth_pack(out_dir: Path, bpm: float = 174.0, bars: int = 4, sr: int = 22050, pad_s: float = 0.25):
    out_dir.mkdir(parents=True, exist_ok=True)
    beat_s = 60.0 / bpm
    bar_s = 4.0 * beat_s
    loop_s = bars * bar_s
    n_loop = int(round(loop_s * sr))
    exact_loop_s = n_loop / sr
    pad_n = int(round(pad_s * sr))
    exact_pad_s = pad_n / sr

    # F minor chord root progression (4 bars: Fm -> Db -> Eb -> Cm)
    roots_hz = [43.65, 34.65, 38.89, 32.70]  # F1, Db1, Eb1, C1
    chords_hz = [
        (174.61, 207.65, 261.63, 311.13),  # Fm7
        (138.59, 174.61, 207.65, 261.63),  # DbMaj7
        (155.56, 196.00, 233.08, 311.13),  # Eb6/9
        (130.81, 155.56, 196.00, 233.08),  # Cm7
    ]

    rng = random.Random(42)
    noise_lut = [rng.uniform(-1.0, 1.0) for _ in range(4096)]

    def write_wrapped_wav(path: Path, samples: list[float]):
        wrapped = samples[-pad_n:] + samples + samples[:pad_n] if pad_n > 0 else samples
        pcm = array.array("h", (max(-32767, min(32767, int(v * 30000.0))) for v in wrapped))
        with wave.open(str(path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(pcm.tobytes())

    def synth_drums(tier: str) -> list[float]:
        buf = [0.0] * n_loop
        # 16th-note step grid per bar (0..15)
        kicks = {
            "liquid":   {0, 10},
            "overland": {0, 6, 10},
            "baja":     {0, 3, 6, 10, 14},
        }[tier]
        snares = {
            "liquid":   {4, 12},
            "overland": {4, 12, 15},
            "baja":     {4, 7, 12, 15},
        }[tier]
        hat_gain = {"liquid": 0.14, "overland": 0.22, "baja": 0.30}[tier]
        step_s = bar_s / 16.0
        for b in range(bars):
            for st in range(16):
                t0 = b * bar_s + st * step_s
                i0 = int(t0 * sr)
                # Hi-hat on 8ths (and 16ths for overland/baja)
                if st % 2 == 0 or tier != "liquid":
                    dur = int(0.032 * sr)
                    g = hat_gain * (1.0 if st % 2 == 0 else 0.55)
                    for k in range(dur):
                        idx = (i0 + k) % n_loop
                        env = math.exp(-k / (0.008 * sr))
                        buf[idx] += g * env * noise_lut[(i0 + k) & 4095]
                if st in kicks:
                    dur = int(0.14 * sr)
                    for k in range(dur):
                        idx = (i0 + k) % n_loop
                        tk = k / sr
                        freq = 44.0 + 115.0 * math.exp(-tk * 38.0)
                        env = math.exp(-tk * 19.0)
                        buf[idx] += 0.72 * env * math.sin(2.0 * math.pi * freq * tk)
                if st in snares:
                    dur = int(0.13 * sr)
                    for k in range(dur):
                        idx = (i0 + k) % n_loop
                        tk = k / sr
                        env = math.exp(-tk * 26.0)
                        body = math.sin(2.0 * math.pi * 195.0 * tk) * math.exp(-tk * 35.0)
                        nz = noise_lut[(i0 + k * 3) & 4095]
                        buf[idx] += (0.35 * body + 0.45 * nz) * env
        return [math.tanh(v * 1.15) * 0.85 for v in buf]

    def synth_bass(tier: str) -> list[float]:
        buf = [0.0] * n_loop
        ph1 = 0.0
        ph2 = 0.0
        for i in range(n_loop):
            t = i / sr
            b = min(bars - 1, int(t / bar_s))
            f0 = roots_hz[b]
            # Subtle rhythmic pulse synchronized to beats
            beat_pos = (t / beat_s) % 1.0
            if tier == "liquid":
                env = 0.82 + 0.18 * math.sin(2.0 * math.pi * t / bar_s)
                ph1 += 2.0 * math.pi * f0 / sr
                v = 0.65 * math.sin(ph1) + 0.16 * math.sin(2.0 * ph1)
            elif tier == "overland":
                detune = 1.007
                ph1 += 2.0 * math.pi * f0 / sr
                ph2 += 2.0 * math.pi * (f0 * detune) / sr
                env = 0.78 + 0.22 * math.exp(-beat_pos * 5.0)
                v = math.tanh((math.sin(ph1) + math.sin(ph2) + 0.4 * math.sin(2.0 * ph1)) * 1.2) * 0.65
            else:  # baja reese bass
                detune = 1.014
                lfo = 1.0 + 0.35 * math.sin(2.0 * math.pi * (t / beat_s) * 2.0)
                ph1 += 2.0 * math.pi * f0 / sr
                ph2 += 2.0 * math.pi * (f0 * detune) / sr
                env = 0.85 + 0.15 * math.exp(-((t / (beat_s * 0.5)) % 1.0) * 6.0)
                raw = math.sin(ph1) + math.sin(ph2) + 0.55 * math.sin(3.0 * ph1)
                v = math.tanh(raw * (1.8 * lfo)) * 0.72
            buf[i] = v * env
        return buf

    def synth_other(tier: str) -> list[float]:
        buf = [0.0] * n_loop
        step_s = bar_s / 8.0
        for i in range(n_loop):
            t = i / sr
            b = min(bars - 1, int(t / bar_s))
            chord = chords_hz[b]
            bar_pos = (t % bar_s) / bar_s
            # Smooth chord pad envelope across bar edges
            pad_env = min(1.0, bar_pos * 12.0, (1.0 - bar_pos) * 12.0)
            pad = sum(math.sin(2.0 * math.pi * f * t) for f in chord) / len(chord)
            if tier == "liquid":
                shimmer = 0.25 * math.sin(2.0 * math.pi * (chord[2] * 2.0) * t) * (0.5 + 0.5 * math.sin(2.0 * math.pi * t / (bar_s * 2.0)))
                buf[i] = (0.48 * pad + shimmer) * (0.65 + 0.35 * pad_env)
            elif tier == "overland":
                arp_idx = int(t / step_s) % len(chord)
                arp_pos = (t % step_s) / step_s
                arp = math.sin(2.0 * math.pi * (chord[arp_idx] * 2.0) * t) * math.exp(-arp_pos * 7.0)
                buf[i] = 0.32 * pad * pad_env + 0.28 * arp
            else:  # baja lead + stabs
                arp_idx = int(t / (step_s * 0.5)) % len(chord)
                arp_pos = (t % (step_s * 0.5)) / (step_s * 0.5)
                lead = math.tanh(2.2 * math.sin(2.0 * math.pi * (chord[arp_idx] * 2.0) * t)) * math.exp(-arp_pos * 8.0)
                buf[i] = 0.25 * pad * pad_env + 0.36 * lead
        return buf

    tiers = {}
    for tier in ("liquid", "overland", "baja"):
        print(f"Synthesizing {tier} stems...", flush=True)
        write_wrapped_wav(out_dir / f"{tier}_drums.wav", synth_drums(tier))
        write_wrapped_wav(out_dir / f"{tier}_bass.wav", synth_bass(tier))
        write_wrapped_wav(out_dir / f"{tier}_other.wav", synth_other(tier))
        tiers[tier] = {
            "drums": f"{tier}_drums.wav",
            "bass": f"{tier}_bass.wav",
            "other": f"{tier}_other.wav",
        }

    manifest = {
        "pack_id": "demo-dnb-174",
        "title": "TERRENE Procedural Demo — F Minor 174 BPM",
        "bpm": round(bpm, 4),
        "key": "F minor",
        "bars": bars,
        "loop_seconds": round(exact_loop_s, 6),
        "loop_samples": n_loop,
        "pad_seconds": round(exact_pad_s, 6),
        "sample_rate": sr,
        "version": 3,
        "generator": "TERRENE Procedural Synth Demo",
        "tiers": tiers,
    }
    (out_dir / "pack.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"DEMO_PACK_READY: {out_dir / 'pack.json'}")


def main():
    ap = argparse.ArgumentParser(description="Generate a zero-dependency procedural TERRENE demo stem pack")
    ap.add_argument("--out-dir", type=Path, default=Path("web/packs/demo-dnb-174"))
    ap.add_argument("--bpm", type=float, default=174.0)
    ap.add_argument("--bars", type=int, default=4)
    args = ap.parse_args()
    synth_pack(args.out_dir, bpm=args.bpm, bars=args.bars)


if __name__ == "__main__":
    main()
