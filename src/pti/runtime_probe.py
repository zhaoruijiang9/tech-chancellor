"""Read-only runtime probes used by health and the control center."""
from __future__ import annotations

import ctypes
import json
import os
import shutil
import socket
import subprocess
import tempfile
import time
from ctypes import wintypes
from pathlib import Path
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


def _local_docker_info(executable: str) -> dict:
    """Read only the local engine used for PTI. Never inherit a remote context."""
    from .secure_execution import DockerWSL2Backend, ENDPOINT

    with tempfile.TemporaryDirectory(prefix="pti-engine-info-") as folder:
        completed = subprocess.run(
            [executable, "--host", ENDPOINT, "info", "--format", "{{json .}}"],
            env=DockerWSL2Backend.client_environment(Path(folder)),
            stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=4, check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    if completed.returncode:
        diagnostic = (completed.stderr or "").lower()
        # Permission and client errors are not proof that the engine stopped.
        stopped = any(text in diagnostic for text in (
            "cannot find the file specified", "daemon not running", "connection refused",
            "系统找不到指定的文件", "无法找到指定的文件",
        ))
        return {"status": "STOPPED" if stopped else "UNKNOWN", "server_version": None}
    info = json.loads(completed.stdout)
    if not isinstance(info, dict) or not isinstance(info.get("ServerVersion"), str) or not info["ServerVersion"]:
        return {"status": "UNKNOWN", "server_version": None}
    # The full response can include account, registry, network and path details.
    facts = {key: info.get(key) is True for key in ("MemoryLimit", "PidsLimit", "CpuCfsQuota")}
    for key in ("OSType", "KernelVersion", "ServerVersion"):
        value = info.get(key)
        facts[key] = value if isinstance(value, str) and 0 < len(value) <= 140 else ""
    return {"status": "RUNNING", "server_version": facts["ServerVersion"], "engine": facts}


def probe_docker(ttl: float = 300.0) -> dict:
    def run() -> dict:
        executable = shutil.which("docker.exe" if os.name == "nt" else "docker")
        if not executable:
            return {"status": "NOT_INSTALLED", "server_version": None}
        try:
            if os.name == "nt":
                return _local_docker_info(executable)
            completed = subprocess.run(
                [executable, "version", "--format", "{{.Server.Version}}"],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=4,
                check=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, ValueError, RecursionError, subprocess.TimeoutExpired):
            return {"status": "UNKNOWN", "server_version": None}
        if completed.returncode == 0 and completed.stdout.strip():
            return {"status": "RUNNING", "server_version": completed.stdout.strip()[:80]}
        return {"status": "STOPPED", "server_version": None}

    return _cached("docker", ttl, run)


# Dashboard-only observations stay outside the qualified execution profile.
def _check_observed_engine(info: dict, proof: dict) -> None:
    from .secure_execution import SandboxRejected
    if info.get('OSType') != 'linux' or 'WSL2' not in info.get('KernelVersion', ''):
        raise SandboxRejected('WSL2_LINUX_BACKEND_REQUIRED')
    for key in ('KernelVersion', 'ServerVersion'):
        if info.get(key) != proof['backend'].get(key):
            raise SandboxRejected('BACKEND_CHANGED_REPEAT_CONTAINMENT_TEST')
    if not all(info.get(key) for key in ('MemoryLimit', 'PidsLimit', 'CpuCfsQuota')):
        raise SandboxRejected('RESOURCE_LIMIT_SUPPORT_REQUIRED')


def _observed_health(config: dict, proof: dict, docker: dict | None) -> str:
    from .secure_execution import SandboxRejected
    if not docker or docker.get('status') != 'RUNNING':
        return 'CHECKED_AT_EXECUTION'
    info = docker.get('engine')
    if not isinstance(info, dict):
        return 'ENGINE_UNCONFIRMED'
    try:
        client = shutil.which('docker.exe')
        pinned = Path(config['docker_path'])
        if not client or not pinned.is_absolute() or not pinned.samefile(client):
            return 'CLIENT_UNCONFIRMED'
        _check_observed_engine(info, proof)
        return 'ENGINE_MATCH'
    except SandboxRejected as error:
        return str(error)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return 'ENGINE_UNCONFIRMED'


def observed_execution_status(root: str | Path, *, docker: dict | None) -> dict:
    """Compare a local read-only probe. This cannot authorize execution."""
    from .secure_execution import _verified_config, secure_execution_status, SandboxRejected
    status = secure_execution_status(root)
    if status["status"] == "VERIFIED_RECEIPT":
        try:
            config, proof = _verified_config(Path(root))
            status["runtime_health"] = _observed_health(config, proof, docker)
        except (SandboxRejected, OSError):
            status["runtime_health"] = "ENGINE_UNCONFIRMED"
    return status


def trial_readiness(root: Path, *, ttl: float = 90) -> dict:
    """Cache only environment facts. Never cache the live pause switch."""
    from .trial_readiness import check_trials

    def inspect():
        report = check_trials(root)
        return {key: report[key] for key in ("status", "engine", "runtimes")}

    return _cached(f"trial-readiness:{root}", ttl, inspect)
