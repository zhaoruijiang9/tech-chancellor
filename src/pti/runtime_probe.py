"""Read-only runtime probes used by health and the control center."""
from __future__ import annotations

import ctypes
import os
import shutil
import socket
import subprocess
import time
from ctypes import wintypes
from urllib.parse import urlparse

_CACHE: dict[str, tuple[float, dict]] = {}


def _cached(key: str, ttl: float, producer):
    now = time.monotonic()
    entry = _CACHE.get(key)
    if entry and now - entry[0] < ttl:
        return entry[1]
    value = producer()
    _CACHE[key] = (now, value)
    return value


def process_metrics(pid: int) -> dict | None:
    """Return alive/cpu_seconds for a local PID without spawning PowerShell."""
    if os.name != "nt" or not pid:
        return None
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    handle = kernel32.OpenProcess(0x1000, False, int(pid))  # QUERY_LIMITED_INFORMATION
    if not handle:
        return {"alive": False, "cpu_seconds": None}
    try:
        code = wintypes.DWORD()
        if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
            return None
        if code.value != 259:  # STILL_ACTIVE
            return {"alive": False, "cpu_seconds": None}
        created, exited, kernel_time, user_time = (wintypes.FILETIME() for _ in range(4))
        if not kernel32.GetProcessTimes(handle, ctypes.byref(created), ctypes.byref(exited),
                                        ctypes.byref(kernel_time), ctypes.byref(user_time)):
            return {"alive": True, "cpu_seconds": None}

        def seconds(value: wintypes.FILETIME) -> float:
            ticks = (value.dwHighDateTime << 32) | value.dwLowDateTime
            return ticks / 10_000_000

        return {"alive": True, "cpu_seconds": round(seconds(kernel_time) + seconds(user_time), 3)}
    finally:
        kernel32.CloseHandle(handle)


def _codex_target() -> tuple[str, int, str]:
    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
    if proxy:
        parsed = urlparse(proxy if "://" in proxy else "http://" + proxy)
        if parsed.hostname:
            return parsed.hostname, parsed.port or 8080, "PROXY"
    return "api.openai.com", 443, "DIRECT"


def probe_codex(ttl: float = 300.0) -> dict:
    def run() -> dict:
        executable = os.environ.get("PTI_CODEX_EXE") or shutil.which("codex")
        if not executable:
            return {"status": "NOT_CONFIGURED", "network": None, "target": None, "via": None}
        host, port, via = _codex_target()
        started = time.monotonic()
        try:
            with socket.create_connection((host, port), timeout=1.0):
                network = "REACHABLE"
        except OSError as error:
            network = "UNREACHABLE"
            return {"status": "CONFIGURED", "network": network, "target": f"{host}:{port}",
                    "via": via, "latency_ms": round((time.monotonic() - started) * 1000),
                    "error": type(error).__name__}
        return {"status": "CONFIGURED", "network": network, "target": f"{host}:{port}",
                "via": via, "latency_ms": round((time.monotonic() - started) * 1000)}

    return _cached("codex", ttl, run)


def probe_docker(ttl: float = 300.0) -> dict:
    def run() -> dict:
        executable = shutil.which("docker")
        if not executable:
            return {"status": "NOT_INSTALLED", "server_version": None}
        try:
            completed = subprocess.run(
                [executable, "version", "--format", "{{.Server.Version}}"],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=4,
                check=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, subprocess.TimeoutExpired):
            return {"status": "UNKNOWN", "server_version": None}
        if completed.returncode == 0 and completed.stdout.strip():
            return {"status": "RUNNING", "server_version": completed.stdout.strip()[:80]}
        detail = (completed.stderr or completed.stdout or "").strip().splitlines()
        return {"status": "STOPPED", "server_version": None,
                "detail": detail[-1].replace("\ufffd", "?")[:200] if detail else ""}

    return _cached("docker", ttl, run)
