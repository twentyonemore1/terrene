#!/usr/bin/env python3
"""
TERRENE Priority Yield Gate (FAIL-CLOSED).

Guarantees that optional background AI music generation (ACE Music V1 Flash / Demucs)
never interferes with higher-priority host workloads:
  1. Optional custom idle-check hook commands (--busy-cmd / TERRENE_IDLE_CMD):
     Must exit 0 to indicate the host is idle; any non-zero exit or timeout yields.
  2. Optional ComfyUI / HTTP queue endpoints (--comfy-port, e.g. 8188):
     Yields if any queue_running or queue_pending jobs exist.
  3. NVIDIA GPU headroom (--min-free-mib, --max-util-pct via nvidia-smi).
  4. Host RAM headroom (--min-mem-gb via /proc/meminfo on Linux).

Always returns a structured decision JSON with exact reasons when yielding.
"""
import argparse
import json
import os
import shlex
import subprocess
import sys
import urllib.request
from pathlib import Path


def check_idle_hook(cmd_str: str | None) -> tuple[bool, str]:
    if not cmd_str:
        return True, "No custom idle-check hook configured"
    try:
        args = shlex.split(cmd_str)
        p = subprocess.run(args, timeout=8, capture_output=True, text=True)
        if p.returncode == 0:
            detail = (p.stdout or "").strip().splitlines()
            return True, detail[0] if detail else "Idle-check hook returned 0"
        msg = (p.stderr or p.stdout or f"rc={p.returncode}").strip().splitlines()
        return False, f"Idle-check hook yielded: {msg[0] if msg else p.returncode}"
    except Exception as e:
        return False, f"Fail-closed: idle-check hook error ({e})"


def check_mem_available_gb(min_gb: float = 16.0) -> tuple[bool, str]:
    meminfo = Path("/proc/meminfo")
    if not meminfo.exists():
        return True, "Non-Linux host (/proc/meminfo absent; skipped)"
    try:
        for line in meminfo.read_text(encoding="utf-8").splitlines():
            if line.startswith("MemAvailable:"):
                kb = int(line.split()[1])
                gb = kb / (1024 * 1024)
                if gb < min_gb:
                    return False, f"MemAvailable {gb:.1f} GiB < {min_gb:.0f} GiB floor"
                return True, f"MemAvailable {gb:.1f} GiB OK"
    except Exception as e:
        return False, f"Fail-closed: /proc/meminfo unreadable ({e})"
    return False, "MemAvailable not found"


def check_comfy_queues(ports: list[int]) -> tuple[bool, str]:
    if not ports:
        return True, "No ComfyUI ports configured"
    busy = []
    for port in ports:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/queue", timeout=2) as r:
                q = json.loads(r.read().decode())
                n = len(q.get("queue_running", [])) + len(q.get("queue_pending", []))
                if n > 0:
                    busy.append(f":{port}({n})")
        except Exception:
            pass
    if busy:
        return False, f"ComfyUI active queues: {', '.join(busy)}"
    return True, "ComfyUI queues idle"


def check_gpu_idle(min_free_mib: int = 12000, max_util_pct: int = 15) -> tuple[bool, str, int | None]:
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=index,memory.free,utilization.gpu", "--format=csv,noheader,nounits"],
            timeout=5, text=True,
        )
        candidates = []
        details = []
        for ln in out.strip().splitlines():
            parts = [p.strip() for p in ln.split(",")]
            if len(parts) != 3:
                continue
            idx, free_m, util = int(parts[0]), int(parts[1]), int(parts[2])
            details.append(f"GPU{idx}: {free_m}MiB free, {util}% util")
            if free_m >= min_free_mib and util <= max_util_pct:
                candidates.append(idx)
        if candidates:
            return True, f"Idle GPU(s) {candidates} ({'; '.join(details)})", candidates[0]
        return False, f"All GPUs busy ({'; '.join(details)})", None
    except FileNotFoundError:
        return False, "No NVIDIA GPU detected (use --cpu-only for CPU-capped Demucs)", None
    except Exception as e:
        return False, f"Fail-closed: nvidia-smi failed ({e})", None


def evaluate(
    require_gpu: bool = True,
    min_mem_gb: float = 16.0,
    min_free_mib: int = 12000,
    max_util_pct: int = 15,
    comfy_ports: list[int] | None = None,
    idle_cmd: str | None = None,
) -> dict:
    reasons = []
    checks = {}

    hook = idle_cmd if idle_cmd is not None else os.environ.get("TERRENE_IDLE_CMD")
    ok_h, msg_h = check_idle_hook(hook)
    checks["idle_hook"] = {"ok": ok_h, "detail": msg_h}
    if not ok_h:
        reasons.append(msg_h)

    ok_m, msg_m = check_mem_available_gb(min_mem_gb)
    checks["memory"] = {"ok": ok_m, "detail": msg_m}
    if not ok_m:
        reasons.append(msg_m)

    gpu_idx = None
    if require_gpu:
        ports = comfy_ports if comfy_ports is not None else [8188]
        ok_c, msg_c = check_comfy_queues(ports)
        checks["comfyui"] = {"ok": ok_c, "detail": msg_c}
        if not ok_c:
            reasons.append(msg_c)
        ok_g, msg_g, gpu_idx = check_gpu_idle(min_free_mib=min_free_mib, max_util_pct=max_util_pct)
        checks["gpu"] = {"ok": ok_g, "detail": msg_g, "selected_gpu": gpu_idx}
        if not ok_g:
            reasons.append(msg_g)

    return {
        "allowed": len(reasons) == 0,
        "selected_gpu": gpu_idx,
        "yield_reasons": reasons,
        "checks": checks,
    }


def main():
    ap = argparse.ArgumentParser(description="TERRENE Fail-Closed Resource Yield Gate")
    ap.add_argument("--cpu-only", action="store_true", help="Skip GPU and ComfyUI checks")
    ap.add_argument("--min-mem-gb", type=float, default=16.0)
    ap.add_argument("--min-free-mib", type=int, default=12000)
    ap.add_argument("--max-util-pct", type=int, default=15)
    ap.add_argument("--comfy-port", type=int, action="append", default=None, help="Repeatable ComfyUI port to check")
    ap.add_argument("--idle-cmd", default=None, help="Optional shell command that must exit 0 when host is idle")
    args = ap.parse_args()

    res = evaluate(
        require_gpu=not args.cpu_only,
        min_mem_gb=args.min_mem_gb,
        min_free_mib=args.min_free_mib,
        max_util_pct=args.max_util_pct,
        comfy_ports=args.comfy_port,
        idle_cmd=args.idle_cmd,
    )
    print(json.dumps(res, indent=2))
    sys.exit(0 if res["allowed"] else 2)


if __name__ == "__main__":
    main()
