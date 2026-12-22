"""Shared helpers: run the real command-line program in a child process."""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ORACLE = ROOT / "tests" / "oracle" / "acceptance-oracle-v1.0.json"
TIMEOUT = 20


def command(args):
    """The documented invocation, as an argument list (no shell)."""
    return [sys.executable, "-B", "-m", "recording_audit", *args]


def environment(**extra):
    """A small explicit environment for child runs; nothing is inherited."""
    env = {"PATH": os.defpath}
    env.update(extra)
    return env


def run_cli(args, stdin_bytes=b"", env=None, cwd=ROOT, timeout=TIMEOUT):
    """Run the program once with stdin fed and then closed. Returns (exit code, stdout bytes, stderr bytes)."""
    proc = subprocess.run(command(args), input=stdin_bytes, capture_output=True, cwd=cwd,
                          env=env if env is not None else environment(), timeout=timeout, shell=False)
    return proc.returncode, proc.stdout, proc.stderr


def stdin_of(case):
    """The case's literal input octets: a list of exact integers 0 to 255, booleans refused."""
    values = case["stdin_bytes"]
    if not isinstance(values, list) or not all(type(v) is int and 0 <= v <= 255 for v in values):
        raise ValueError("stdin_bytes must be a list of integers from 0 to 255")
    return bytes(values)


def load_oracle():
    with open(ORACLE, "rb") as handle:
        return json.loads(handle.read().decode("utf-8"))


def segment(stream, slot, start=None, end=None, data=None):
    """One segment record. By default it is the healthy recording for its slot: scheduled times, expected bytes."""
    return {"data": list(data) if data is not None else [ord(stream), slot, 255 - slot],
            "end": 60 * (slot + 1) if end is None else end, "slot": slot,
            "start": 60 * slot if start is None else start, "stream": stream}


def document(streams=("A",), keep=2, segments=()):
    return json.dumps({"keep": keep, "segments": list(segments), "streams": list(streams)},
                      separators=(",", ":")).encode("ascii")


def answer(status, expected=None, verified=None, findings=()):
    """The exact expected output line, written out by hand."""
    if expected is None:
        body = {"status": status}
    else:
        body = {"expected": expected, "findings": [{"code": c, "slot": s, "stream": t} for t, s, c in findings],
                "status": status, "verified": verified}
    return (json.dumps(body, separators=(",", ":"), sort_keys=True) + "\n").encode("ascii")


INVALID = answer("INVALID")
USAGE = answer("USAGE")
