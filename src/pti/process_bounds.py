"""Bounded subprocess execution with Windows process-tree cleanup.

`subprocess.run(timeout=...)` only terminates the direct child. Codex arrives
through a .cmd shim that starts node.exe and codex.exe; if the shim is killed,
the grandchildren keep inherited pipe handles and the parent blocks forever in
`communicate()`. This helper kills the whole tree before collecting output.
"""
from __future__ import annotations

import os
import signal
import subprocess


def _kill_tree(pid: int) -> None:
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/T", "/F", "/PID", str(pid)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False, timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return
    try:
        os.killpg(pid, signal.SIGKILL)
    except OSError:
        pass


def run_with_tree_timeout(args, *, timeout, input_text=None, env=None, cwd=None,
                          encoding="utf-8", errors="replace"):
    """Run a command and guarantee the entire process tree is gone on timeout."""
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    process = subprocess.Popen(
        args,
        stdin=subprocess.PIPE if input_text is not None else subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
        cwd=cwd,
        creationflags=creationflags,
        start_new_session=os.name != "nt",
    )
    payload = input_text.encode(encoding, errors) if input_text is not None else None
    decode = lambda value: value.decode(encoding, errors) if value else ""
    try:
        stdout, stderr = process.communicate(input=payload, timeout=timeout)
        return subprocess.CompletedProcess(args, process.returncode,
                                           decode(stdout), decode(stderr))
    except subprocess.TimeoutExpired:
        try:
            _kill_tree(process.pid)
        except (OSError, subprocess.TimeoutExpired):
            process.kill()
        stdout = stderr = b""
        try:
            stdout, stderr = process.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            try:
                stdout, stderr = process.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                pass
        error = subprocess.TimeoutExpired(args, timeout)
        error.stdout = decode(stdout)
        error.stderr = decode(stderr)
        raise error
