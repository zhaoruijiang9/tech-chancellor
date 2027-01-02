"""Local engine readiness. Probing cannot fetch images or start a trial."""

from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path

from .common_runtime import RuntimeUnavailable, registered_python
from .runtime_probe import _local_docker_info
from .protected_roots import check_target
from .secure_execution import DockerWSL2Backend, _verified_config
from .tiered_execution import load_profile
from .trial_control import trial_policy


_ERRORS = (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError, subprocess.TimeoutExpired)
_ENGINE_ERRORS = {
    "WSL2_LINUX_BACKEND_REQUIRED", "BACKEND_CHANGED_REPEAT_CONTAINMENT_TEST",
    "RESOURCE_LIMIT_SUPPORT_REQUIRED", "DOCKER_EXECUTABLE_UNAVAILABLE",
    "ISOLATED_DOCKER_CONFIG_MUST_BE_EMPTY", "SANDBOX_NOT_CONFIGURED",
}


def _reason(error: Exception) -> str:
    # Docker diagnostics can include paths, endpoints or credentials.
    message = str(error)
    if message in _ENGINE_ERRORS:
        return message
    if message.startswith("DOCKER_COMMAND_FAILED_info:") or isinstance(error, subprocess.TimeoutExpired):
        return "ENGINE_UNREACHABLE"
    return "CONTAINMENT_UNVERIFIED"


def _desktop_application(client: Path) -> Path | None:
    """Use the installed application next to the verified CLI, never a PATH plugin."""
    if os.name != "nt":
        return None
    for folder, relative in (("LOCALAPPDATA", "Programs/DockerDesktop"), ("ProgramFiles", "Docker/Docker")):
        if not os.environ.get(folder):
            continue
        directory = Path(os.environ[folder]) / relative
        app = directory / "Docker Desktop.exe"
        if (directory.is_absolute() and app.is_file() and app.resolve() == app
                and client.resolve() == directory / "resources/bin/docker.exe"):
            return app
    return None


def _start_desktop(client: Path, deadline: float) -> None:
    app = _desktop_application(client)
    if not app:
        raise RuntimeUnavailable("DESKTOP_INSTALL_NOT_CONFIRMED")
    # Do not accept terms, change the OS startup setting, or pass through Docker contexts.
    allowed = {"SYSTEMROOT", "WINDIR", "APPDATA", "LOCALAPPDATA", "USERPROFILE", "PROGRAMFILES",
               "PROGRAMDATA", "PATH", "TEMP", "TMP", "HOMEDRIVE", "HOMEPATH", "USERNAME", "COMSPEC"}
    env = {k: v for k, v in os.environ.items() if k.upper() in allowed}
    subprocess.Popen([str(app)], cwd=app.parent, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env,
                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    while time.monotonic() < deadline:
        time.sleep(min(2, max(0, deadline - time.monotonic())))
        try:
            if _local_docker_info(str(client))["status"] == "RUNNING":
                return
        except subprocess.TimeoutExpired:
            continue
    raise RuntimeUnavailable("DESKTOP_START_TIMEOUT")


def ensure_trial_engine(root, budget=None) -> None:
    """Check once an eligible, due automatic job is found, before spending model calls."""
    policy = trial_policy(root)
    if policy["mode"] != "AUTO":
        raise RuntimeUnavailable("CHECK_ONLY")
    # Installations without this backend retain the normal, per-contract checks.
    try:
        if not (Path(root) / "state/secure_execution.local.json").exists():
            return
        backend = DockerWSL2Backend(root)
        if policy["start_docker_when_needed"]:
            if not _desktop_application(backend.executable):
                raise RuntimeUnavailable("DESKTOP_INSTALL_NOT_CONFIRMED")
            try:
                observed = _local_docker_info(str(backend.executable))
            except subprocess.TimeoutExpired:
                observed = {"status": "UNKNOWN"}
            if observed["status"] == "STOPPED":
                now = time.monotonic()
                limit = min(now + 90, (budget or {}).get("deadline", now + 90))
                if limit - now < 10:
                    raise RuntimeUnavailable("ACQUISITION_MODEL_OR_TIME_BUDGET_EXHAUSTED")
                _start_desktop(backend.executable, limit)
        # Even a newly started engine must pass the original containment checks.
        backend.health()
    except RuntimeUnavailable:
        raise
    except _ERRORS as error:
        raise RuntimeUnavailable(_reason(error)) from error


def _inventory(backend, image: str) -> str:
    try:
        code, output, error = backend._call("image", "inspect", "--format", "{{.Os}}/{{.Architecture}}",
                                        image, check=False, timeout=5)
        if code:
            return "IMAGE_NOT_FOUND" if "no such image" in error.lower() else "INVENTORY_UNAVAILABLE"
        return "READY" if output.strip() == "linux/amd64" else "PLATFORM_MISMATCH"
    except _ERRORS:
        return "INVENTORY_UNAVAILABLE"


def check_trials(root: str | Path) -> dict:
    """Read the original receipts and local pinned images. No trial or startup path."""
    root = Path(root).absolute()
    policy = trial_policy(root)
    result = {"status": "BLOCKED", "control": policy, "candidate_execution": False,
              "engine": "UNCHECKED", "runtimes": {}}
    try:
        _verified_config(root)
        client_dir = root / "state/secure_execution/docker-config"
        if check_target(root, client_dir) != client_dir or not client_dir.is_dir():
            return {**result, "engine": "CLIENT_NOT_PREPARED"}
        backend = DockerWSL2Backend(root)
        if not _desktop_application(backend.executable):
            return {**result, "engine": "DESKTOP_INSTALL_NOT_CONFIRMED"}
        health = backend.health()
    except _ERRORS as error:
        result["engine"] = _reason(error)
        return result
    result.update(engine=health["status"], version=health["server_version"])
    runtimes = result["runtimes"]
    runtimes["CLI"] = _inventory(backend, backend.config["approved_images"][0])
    try:
        python = registered_python(root, backend.proof)
        runtimes["PYTHON"] = _inventory(backend, python["image"]) if python else "NOT_REGISTERED"
    except _ERRORS:
        runtimes["PYTHON"] = "PYTHON_RECEIPT_INVALID"
    try:
        profile, _ = load_profile(root)
        runtimes["NODE"] = _inventory(backend, profile["node_image"])
    except _ERRORS:
        runtimes["NODE"] = "RISK_PROFILE_UNVERIFIED"
    ready = sum(value == "READY" for value in runtimes.values())
    result["status"] = "READY" if ready == 3 else "PARTIAL" if ready else "BLOCKED"
    return result
