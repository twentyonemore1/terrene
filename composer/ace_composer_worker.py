#!/usr/bin/env python3
"""
TERRENE Async Composer Worker (ACE Music V1 Flash + Priority Yield Gate).

Runs strictly as a low-priority opportunistic background worker:
  - Always evaluates `yield_gate.evaluate(require_gpu=True)` FIRST.
  - Immediately yields (exits 0 with status='yielded') whenever higher-priority host
    workloads are active, GPUs lack VRAM headroom, or host RAM is below the configured floor.
  - When idle, prepares a BPM/key-matched prompt for a local ACE Music V1 Flash endpoint
    so newly generated tracks can be split into beat-locked stems with pack_builder.py.
"""
import argparse
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import yield_gate

MODE_PROMPTS = {
    "liquid": "Old-school atmospheric drum and bass, mid-1990s intelligent jungle, instrumental, lush Rhodes chords, airy pads, rolling crisp breaks, deep warm sub bass, {key}, {bpm} bpm",
    "overland": "Nocturnal desert overland drum and bass, instrumental, cinematic low drones, tough dusty breaks, deep evolving reese bass, focused driving momentum, {key}, {bpm} bpm",
    "baja": "Hard late-1990s techstep drum and bass, instrumental, heavy distorted reese bass, razor-sharp frantic breaks, dark high-octane adrenaline, {key}, {bpm} bpm",
}


def main():
    ap = argparse.ArgumentParser(description="TERRENE Priority-Gated ACE Music Composer")
    ap.add_argument("--tier", choices=list(MODE_PROMPTS.keys()), default="overland")
    ap.add_argument("--bpm", type=float, default=174.0)
    ap.add_argument("--key", default="F minor")
    ap.add_argument("--min-mem-gb", type=float, default=16.0)
    ap.add_argument("--min-free-mib", type=int, default=12000)
    ap.add_argument("--ace-url", default="http://127.0.0.1:23765", help="Local ACE Music V1 Flash endpoint")
    ap.add_argument("--dry-run", action="store_true", help="Check yield gate and print planned caption without generating")
    args = ap.parse_args()

    gate = yield_gate.evaluate(
        require_gpu=True,
        min_mem_gb=args.min_mem_gb,
        min_free_mib=args.min_free_mib,
    )
    caption = MODE_PROMPTS[args.tier].format(key=args.key, bpm=int(round(args.bpm)))

    if not gate["allowed"]:
        print(json.dumps({
            "status": "yielded",
            "reason": "Higher-priority host workload active — zero GPU/RAM touched.",
            "yield_reasons": gate["yield_reasons"],
            "planned_caption": caption,
        }, indent=2))
        sys.exit(0)

    if args.dry_run:
        print(json.dumps({
            "status": "ready_dry_run",
            "selected_gpu": gate["selected_gpu"],
            "ace_url": args.ace_url,
            "planned_caption": caption,
        }, indent=2))
        sys.exit(0)

    try:
        with urllib.request.urlopen(f"{args.ace_url}/health", timeout=3) as r:
            health = r.read().decode("utf-8", errors="replace")
        print(json.dumps({"status": "ace_online", "health": health, "caption": caption}, indent=2))
    except Exception as e:
        print(json.dumps({"status": "ace_offline", "note": f"ACE server not running at {args.ace_url}: {e}", "caption": caption}, indent=2))


if __name__ == "__main__":
    main()
