#!/usr/bin/python3
"""Keep a persistent `lldb -O 'protocol start MCP'` backend alive for launchd."""

from __future__ import annotations

import glob
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
from typing import Optional, Tuple

DISCOVERY_RE = re.compile(r"^lldb-mcp-(\d+)\.json$")
URI_RE = re.compile(r"^connection://(?:\[([^\]]+)\]|([^:/]+)):(\d+)$")


def find_lldb() -> str:
    """Locate the preferred lldb executable."""
    candidates = [
        "/opt/homebrew/opt/lldb/bin/lldb",
        "/usr/local/opt/lldb/bin/lldb",
        shutil.which("lldb"),
    ]
    for path in candidates:
        if path and os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    print("error: could not find executable lldb binary", file=sys.stderr)
    sys.exit(1)


def _is_live_lldb_pid(pid: int) -> bool:
    """Return True if pid is alive and corresponds to an lldb process."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        pass

    result = subprocess.run(
        ["/bin/ps", "-p", str(pid), "-o", "comm="],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        check=False,
    )
    return result.returncode == 0 and "lldb" in result.stdout.strip().lower()


def _parse_connection_uri(uri: object) -> Optional[Tuple[str, int]]:
    """Parse connection://[host]:port or connection://host:port into (host, port)."""
    if not isinstance(uri, str):
        return None
    match = URI_RE.match(uri.strip())
    if not match:
        return None
    host = match.group(1) or match.group(2)
    port = int(match.group(3))
    if not host or not (1 <= port <= 65535):
        return None
    return host, port


def _is_endpoint_reachable(host: str, port: int) -> bool:
    """Return True if a TCP listener accepts a connection on (host, port)."""
    try:
        with socket.create_connection((host, port), timeout=0.25):
            return True
    except OSError:
        return False


def _unlink_quietly(path: str) -> None:
    """Remove path if it exists, ignoring FileNotFoundError."""
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass


def prune_stale_discovery_files(lldb_dir: str) -> None:
    """Remove dead or unreachable lldb-mcp-*.json discovery files."""
    pattern = os.path.join(lldb_dir, "lldb-mcp-*.json")
    for path in glob.glob(pattern):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, json.JSONDecodeError):
            _unlink_quietly(path)
            continue

        if not isinstance(data, dict):
            _unlink_quietly(path)
            continue

        pid_val = data.get("pid")
        pid: Optional[int] = None
        if isinstance(pid_val, int) and not isinstance(pid_val, bool) and pid_val > 0:
            pid = pid_val
        else:
            name_match = DISCOVERY_RE.match(os.path.basename(path))
            if name_match:
                parsed_pid = int(name_match.group(1))
                if parsed_pid > 0:
                    pid = parsed_pid

        if pid is not None and _is_live_lldb_pid(pid):
            continue

        endpoint = _parse_connection_uri(data.get("connection_uri"))
        if endpoint is None or not _is_endpoint_reachable(endpoint[0], endpoint[1]):
            _unlink_quietly(path)


def _close_stdin(proc: subprocess.Popen[bytes]) -> None:
    """Safely close proc.stdin if still open."""
    if proc.stdin is not None and not proc.stdin.closed:
        try:
            proc.stdin.close()
        except OSError:
            pass


def main() -> int:
    os.umask(0o077)
    lldb_dir = os.path.expanduser("~/.lldb")
    os.makedirs(lldb_dir, mode=0o700, exist_ok=True)

    lldb_bin = find_lldb()
    prune_stale_discovery_files(lldb_dir)

    proc = subprocess.Popen(
        [lldb_bin, "-O", "protocol start MCP"],
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    stopping = False

    def handle_signal(_signum: int, _frame: object) -> None:
        nonlocal stopping
        stopping = True
        _close_stdin(proc)
        if proc.poll() is None:
            try:
                proc.terminate()
            except ProcessLookupError:
                pass

    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT, handle_signal)

    discovery_file = os.path.join(lldb_dir, f"lldb-mcp-{proc.pid}.json")
    try:
        returncode = proc.wait()
    finally:
        _close_stdin(proc)
        if proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
            except ProcessLookupError:
                pass
        _unlink_quietly(discovery_file)

    if stopping:
        return 0
    return returncode if returncode != 0 else 1


if __name__ == "__main__":
    sys.exit(main())
