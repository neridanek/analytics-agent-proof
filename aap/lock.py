"""Locks for the shared machine: one local model at a time, at most four `claude -p` calls at once.

Paths: AAP_LOCK_DIR, default ~/.cache/analytics-agent-proof/.
"""

import fcntl
import os
import time
from contextlib import contextmanager
from pathlib import Path

CLAUDE_SLOTS = 4


def lock_dir(env=None):
    env = os.environ if env is None else env
    return Path(env.get("AAP_LOCK_DIR") or Path.home() / ".cache" / "analytics-agent-proof")


@contextmanager
def model(env=None):
    """Exclusive lock for a run on the local llama-server (the Mac holds one model at a time)."""
    path = lock_dir(env) / "model.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a+") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            yield path
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


@contextmanager
def claude_slot(env=None, slots=CLAUDE_SLOTS, poll_s=0.2):
    """One of `slots` slots; blocks until one is free (subscription limit: 4 calls at once)."""
    base = lock_dir(env)
    base.mkdir(parents=True, exist_ok=True)
    while True:
        for i in range(slots):
            fh = open(base / f"claude-slot-{i}.lock", "a+")
            try:
                fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                fh.close()
                continue
            try:
                yield i
            finally:
                fcntl.flock(fh, fcntl.LOCK_UN)
                fh.close()
            return
        time.sleep(poll_s)
