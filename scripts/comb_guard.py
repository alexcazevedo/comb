"""Bound one local POSIX process group; charge its full declared allowance up front."""
import argparse
import fcntl
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time


def positive(value):
    n = int(value)
    if n <= 0:
        raise ValueError("Expected a positive integer")
    return n


def save(path, state):
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", delete=False) as f:
        json.dump(state, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)
    fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("state", type=Path)
    sp = p.add_subparsers(dest="op", required=True)
    init = sp.add_parser("init")
    for key in ("cents", "seconds", "calls"):
        init.add_argument("--" + key, type=positive, required=True)
    run = sp.add_parser("run")
    run.add_argument("--reserve", type=int, required=True)
    run.add_argument("--seconds", type=positive, required=True)
    run.add_argument("--label", required=True)
    run.add_argument("argv", nargs=argparse.REMAINDER)
    sp.add_parser("status")
    a = p.parse_args()
    path = a.state.resolve()
    with open(str(path) + ".lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if a.op == "init":
            if path.exists():
                raise ValueError("Run already initialized")
            save(path, dict(remaining_cents=a.cents, deadline=time.time()+a.seconds,
                            remaining_calls=a.calls, history=[]))
            return 0
        state = json.loads(path.read_text())
        if a.op == "status":
            print(json.dumps(state))
            return 0
        argv = a.argv[1:] if a.argv[:1] == ["--"] else a.argv
        timeout = min(a.seconds, math.floor(state["deadline"]-time.time()))
        if not argv or timeout < 1 or a.reserve < 0 or a.reserve > state["remaining_cents"] or state["remaining_calls"] < 1:
            raise ValueError("Dispatch refused: command, deadline, calls or allowance")
        state["remaining_calls"] -= 1
        state["remaining_cents"] -= a.reserve
        event = dict(label=a.label, reserved_cents=a.reserve, status="dispatched")
        state["history"].append(event)
        save(path, state)
        proc = subprocess.Popen(argv, start_new_session=True)
        try:
            try:
                code = proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                code = 124
        finally:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
        event.update(status="finished", exit_code=code)
        save(path, state)
        return code if code >= 0 else 128-code


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError) as exc:
        sys.exit(str(exc))
