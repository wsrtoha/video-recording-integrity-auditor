#!/usr/bin/env python3
"""Run the eight labeled demonstration scenarios through the real command and summarize them.

Usage, from the repository root:
  python3 -B demo/run_demo.py                     print the Markdown summary
  python3 -B demo/run_demo.py --output NEW_DIR    also write results.json and summary.md into NEW_DIR

Each scenario feeds one invented archive from demo/inputs/ to `python -B -m recording_audit audit` in a child
process. It then checks the exact output line, the exit code and an empty standard error against
demo/scenarios.json. The status (CLEAN or FINDINGS) is what the tool answered. The check (PASS or FAIL) says
whether that answer was the expected one, so FINDINGS with exit 1 is an expected answer here, not a failure of
the demonstration.

NEW_DIR must not exist, must not contain a .. component, and none of its existing parent directories may be a
symbolic link. The runner creates it with an exclusive mkdir, so an existing path or a dangling link is never
replaced, and writes each file with an exclusive create. If any write fails, including the summary on standard
output, or the run is interrupted, the runner tries to remove the directory it created. Cleanup ignores errors,
so check for partial output after a failure.

A scenario whose input is missing or whose child run times out is reported as a FAIL row, not a crash.

Exit: 0 every check passed, 1 a check failed, 130 interrupted, 2 bad usage, unreadable or malformed
scenarios, an output directory that was refused or not written, or a failed write to standard output.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "demo"
STATUSES = ("CLEAN", "FINDINGS", "USAGE", "INVALID", "IO_ERROR")
MEANINGS = {
    "RETENTION": "a slot older than the retention window is still in the archive",
    "GAP": "a slot inside the retention window has no segment",
    "TIMESTAMP": "a retained segment's start or end differs from its scheduled minute",
    "HASH_MISMATCH": "a retained segment's bytes differ from the reference bytes for its slot",
}
LIMITATIONS = [
    {"id": "invented-data-only",
     "text": "Every stream, slot, time and byte is invented. Nothing here reads video or describes a real system."},
    {"id": "fixture-equality-only",
     "text": "SHA-256 compares two short byte strings. It shows fixture equality, not authenticity or integrity of media."},
    {"id": "relative-time-only",
     "text": "Times are relative seconds on a fixed six-minute timeline. No clock, time zone or real schedule is used."},
]


SCENARIO_KEYS = {"id": str, "label": str, "input": str, "expect_exit": int, "expect_stdout": str}


def _read_scenarios():
    with open(DEMO / "scenarios.json", encoding="utf-8") as handle:
        return json.load(handle)


def load_scenarios():
    """Read demo/scenarios.json and check its shape. Raises OSError or ValueError."""
    scenarios = _read_scenarios()
    if not isinstance(scenarios, list) or not scenarios:
        raise ValueError("scenarios must be a non-empty list")
    for scenario in scenarios:
        if not isinstance(scenario, dict) or set(scenario) != set(SCENARIO_KEYS) or not all(
                type(scenario[k]) is t for k, t in SCENARIO_KEYS.items()):
            raise ValueError("a scenario has the wrong shape")
    return scenarios


def failed_row(scenario, reason):
    return {"id": scenario["id"], "label": scenario["label"], "exit": -1, "status": "NO_ANSWER", "answer": None,
            "note": reason, "check": "FAIL"}


def run_scenario(scenario):
    try:
        data = (ROOT / scenario["input"]).read_bytes()
    except OSError:
        return failed_row(scenario, "The input file could not be read.")
    try:
        proc = subprocess.run([sys.executable, "-B", "-m", "recording_audit", "audit"], input=data,
                              capture_output=True, cwd=ROOT, env={"PATH": os.defpath}, timeout=30, shell=False)
    except subprocess.TimeoutExpired:
        return failed_row(scenario, "The command did not finish within 30 seconds.")
    stdout = proc.stdout.decode("ascii", "replace")
    passed = (proc.returncode == scenario["expect_exit"] and stdout == scenario["expect_stdout"]
              and proc.stderr == b"")
    try:
        answer = json.loads(stdout)
        status = answer["status"]
    except (ValueError, KeyError, TypeError):
        answer, status = None, "NO_ANSWER"
    return {"id": scenario["id"], "label": scenario["label"], "exit": proc.returncode, "status": status,
            "answer": answer, "note": "", "check": "PASS" if passed else "FAIL"}


def build(scenarios=None):
    scenarios = scenarios if scenarios is not None else load_scenarios()
    rows = [run_scenario(s) for s in scenarios]
    counts = {"statuses": {s: sum(r["status"] == s for r in rows) for s in STATUSES if any(r["status"] == s for r in rows)},
              "checks": {c: sum(r["check"] == c for r in rows) for c in ("PASS", "FAIL")}}
    return {"command": "python -B -m recording_audit audit", "scenarios": rows, "counts": counts,
            "limitations": LIMITATIONS}


def cells(answer):
    if not answer or "expected" not in answer:
        return "none", "none"
    found = ", ".join("%s%d %s" % (f["stream"], f["slot"], f["code"]) for f in answer["findings"]) or "none"
    return "%d of %d" % (answer["verified"], answer["expected"]), found


def markdown(results):
    lines = ["# Demonstration summary", "",
             "Each row ran the real command once. Status is the tool's answer; check says whether it matched "
             "the expected answer. Findings are listed as stream and slot, then code.", "",
             "| Case | Scenario | Status | Verified | Findings | Exit | Check |",
             "|---|---|---|---|---|---|---|"]
    for r in results["scenarios"]:
        verified, found = cells(r["answer"])
        lines.append("| %s | %s | %s | %s | %s | %d | %s |" % (r["id"], r["label"], r["status"], verified, found,
                                                               r["exit"], r["check"]))
        if r["note"]:
            lines.append("|  | %s |  |  |  |  |  |" % r["note"])
    c = results["counts"]
    lines += ["", "Checks: %d PASS, %d FAIL. Statuses: %s." % (
        c["checks"]["PASS"], c["checks"]["FAIL"], ", ".join("%d %s" % (n, s) for s, n in c["statuses"].items())),
        "", "## What the codes mean", ""]
    lines += ["- %s: %s." % (code, text) for code, text in MEANINGS.items()]
    lines += ["", "## Limitations", ""]
    lines += ["- LIMITATION %s: %s" % (item["id"], item["text"]) for item in results["limitations"]]
    return "\n".join(lines) + "\n"


def write_file(directory, name, text):
    fd = os.open(os.path.join(directory, name), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


class UnsafePath(Exception):
    """The output path uses .. or passes through a symbolic link."""


def check_ancestors(target):
    """Refuse a target that uses a .. component or whose existing parent directories include a symbolic link.

    A .. component is refused before anything else, because a path such as link/../out would resolve through
    the link while a normalized path would hide it.
    """
    if ".." in target.replace(os.sep, "/").split("/"):
        raise UnsafePath()
    parent = os.path.dirname(os.path.abspath(target))
    while True:
        if os.path.islink(parent):
            raise UnsafePath()
        above = os.path.dirname(parent)
        if above == parent:
            return
        parent = above


def publish(target, files):
    """Create target exclusively, write every file into it, and remove it again if anything fails."""
    check_ancestors(target)
    os.mkdir(target, 0o755)
    try:
        for name, text in files.items():
            write_file(target, name, text)
    except BaseException:
        shutil.rmtree(target, ignore_errors=True)
        raise


def run(args):
    if args and not (len(args) == 2 and args[0] == "--output"):
        print("usage: python3 -B demo/run_demo.py [--output NEW_DIR]", file=sys.stderr)
        return 2
    try:
        scenarios = load_scenarios()
    except (OSError, ValueError):
        print("cannot read demo/scenarios.json", file=sys.stderr)
        return 2
    results = build(scenarios)
    summary = markdown(results)
    created = None
    if args:
        try:
            publish(args[1], {"results.json": json.dumps(results, indent=2, sort_keys=True) + "\n",
                              "summary.md": summary})
        except FileExistsError:
            print("the output directory must not exist yet", file=sys.stderr)
            return 2
        except UnsafePath:
            print("the output path must not use .. or pass through a symbolic link", file=sys.stderr)
            return 2
        except OSError:
            print("cannot write the output directory", file=sys.stderr)
            return 2
        created = args[1]
    try:
        try:
            sys.stdout.write(summary)
            sys.stdout.flush()
        except OSError:
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except OSError:
                pass
            if created:
                shutil.rmtree(created, ignore_errors=True)
            return 2
    except KeyboardInterrupt:
        if created:
            shutil.rmtree(created, ignore_errors=True)
        raise
    return 0 if results["counts"]["checks"]["FAIL"] == 0 else 1


def main(args):
    """Run once. Ctrl-C ends the runner with exit 130, after removing any output directory it created."""
    try:
        return run(args)
    except KeyboardInterrupt:
        return 130

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
