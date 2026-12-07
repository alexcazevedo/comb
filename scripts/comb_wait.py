"""Wait for operator-provisioned inputs. Exit 0 when ready, 75 on expiry."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import time


def positive(value):
    value = int(value)
    if value < 1:
        raise argparse.ArgumentTypeError("expected positive seconds")
    return value


def probe(argv, deadline):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        return False
    try:
        result = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, timeout=min(5, remaining),
                                env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--probes", type=Path, required=True)
    parser.add_argument("--seconds", type=positive, required=True)
    parser.add_argument("--interval", type=positive, default=15)
    args = parser.parse_args()
    checks = json.loads(args.probes.read_text())
    if not isinstance(checks, dict) or any(
        not re.fullmatch(r"[a-zA-Z0-9_-]{1,48}", label) or label == "repository"
        or not isinstance(argv, list) or not argv or not all(isinstance(x, str) and x for x in argv)
        for label, argv in checks.items()
    ):
        parser.error("expected a mapping of probe labels to nonempty argument lists")
    deadline = time.monotonic() + args.seconds
    previous = None
    while True:
        if previous and time.monotonic() >= deadline:
            print("expired:", ", ".join(previous), flush=True)
            return 75
        repo = args.repo.resolve()
        ready = (repo / ".git").exists() and probe(["git", "-C", str(repo), "rev-parse", "--verify", "HEAD"], deadline)
        missing = [] if ready else ["repository"]
        missing.extend(label for label, argv in checks.items() if not probe(argv, deadline))
        if not missing:
            print("ready", flush=True)
            return 0
        if missing != previous:
            print("waiting:", ", ".join(missing), flush=True)
            previous = missing
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            print("expired:", ", ".join(missing), flush=True)
            return 75
        time.sleep(min(args.interval, remaining))


if __name__ == "__main__":
    raise SystemExit(main())
