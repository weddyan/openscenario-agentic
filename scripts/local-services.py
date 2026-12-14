# SPDX-License-Identifier: MPL-2.0

"""Supervise the services started by the local launcher."""

import fcntl
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path


def stop(mode, control_path):
    """Request shutdown and wait for confirmation."""
    with socket.socket(socket.AF_UNIX) as control:
        control.settimeout(15)
        try:
            control.connect(str(control_path))
        except (FileNotFoundError, ConnectionRefusedError):
            print(f"No managed {mode} services are running.")
            return
        control.shutdown(socket.SHUT_WR)
        if control.recv(1) != b"1":
            raise SystemExit(
                f"{mode} supervisor exited before confirming shutdown."
            )
    print(f"Managed {mode} services stopped.")


def shutdown(process):
    """Stop the launcher process group, including any remaining descendants."""
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    deadline = time.monotonic() + 5
    while group_running(process.pid):
        if time.monotonic() >= deadline:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            break
        time.sleep(0.1)
    process.wait()


def group_running(group_id):
    """Check for live group members, ignoring zombies pending reaping."""
    listing = subprocess.check_output(
        ["ps", "-ax", "-o", "pgid=,stat="], text=True
    )
    return any(
        group == str(group_id) and not state.startswith("Z")
        for group, state in (line.split() for line in listing.splitlines())
    )


def supervise(mode, control_path):
    """Keep the local launcher and its children in one stoppable group."""
    control_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with control_path.with_name(f"{mode}.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit(
                f"Managed {mode} services are already running."
            ) from None
        control_path.unlink(missing_ok=True)
        with socket.socket(socket.AF_UNIX) as control:
            control.bind(str(control_path))
            try:
                return serve(control, mode)
            finally:
                control_path.unlink(missing_ok=True)


def serve(control, mode):
    """Handle a stop request or terminal signal while the launcher runs."""
    stopping = False

    def request_stop(*_):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGINT, request_stop)
    signal.signal(signal.SIGTERM, request_stop)
    control.listen()
    control.settimeout(0.2)
    marker = f"STUDIO_MANAGED_{mode.upper()}"
    process = subprocess.Popen(
        ["bash", "scripts/local.sh", mode],
        start_new_session=True,
        env={**os.environ, marker: "1"},
    )
    client = None
    try:
        while not stopping and process.poll() is None:
            try:
                client, _ = control.accept()
                break
            except socket.timeout:
                continue
    finally:
        shutdown(process)
        if client is not None:
            with client:
                try:
                    client.sendall(b"1")
                except BrokenPipeError:
                    pass
    return 0 if stopping or client is not None else process.returncode


if __name__ == "__main__":
    mode, action = sys.argv[1:]
    control_path = Path(".runtime") / mode / "control.sock"
    if action == "stop":
        stop(mode, control_path)
    else:
        sys.exit(supervise(mode, control_path))
