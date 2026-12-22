"""Isolation and repeatability: parallel runs, hash seeds, no echo, no writes, no network, no shell."""
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import unittest

from support import INVALID, ROOT, environment, load_oracle, run_cli, TIMEOUT, stdin_of

# Runs the program under an audit hook that records any attempt to open a file for writing, use a socket,
# start a process or remove a file. The hook only records; it reports on stderr at exit, where the test
# requires silence.
AUDITED = r"""
import atexit, os, runpy, sys
seen = []
WRITE = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC
def hook(event, args):
    if event.startswith(("socket.", "subprocess.", "os.exec", "os.posix_spawn", "os.spawn", "os.fork",
                         "os.system", "os.remove", "os.rename", "os.mkdir", "shutil.", "tempfile.")):
        seen.append(event)
    elif event == "open" and len(args) > 2 and isinstance(args[2], int) and args[2] & WRITE:
        seen.append(event)
    elif event == "open" and len(args) > 1 and isinstance(args[1], str) and any(m in args[1] for m in "wax+"):
        seen.append(event)
def report():
    if seen:
        os.write(2, ("FORBIDDEN " + ",".join(sorted(set(seen))) + "\n").encode())
atexit.register(report)
sys.addaudithook(hook)
sys.argv = ["recording_audit"] + sys.argv[1:]
runpy.run_module("recording_audit", run_name="__main__", alter_sys=True)
"""


def sample_cases():
    return [c for c in load_oracle() if c["id"] in ("T01", "T03", "T06", "T08", "T10", "T58", "T60", "T111", "T119", "T126", "T135")]


class Isolation(unittest.TestCase):
    def test_parallel_independent_runs(self):
        cases = load_oracle()
        results = {}

        def worker(case):
            results[case["id"]] = run_cli(case["args"], stdin_of(case))

        threads = [threading.Thread(target=worker, args=(case,)) for case in cases[:24]]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(TIMEOUT + 5)
        for case in cases[:24]:
            self.assertEqual(results[case["id"]], (case["exit"], case["stdout"].encode(), case["stderr"].encode()))

    def test_same_bytes_under_different_hash_seeds(self):
        for case in sample_cases():
            runs = {run_cli(case["args"], stdin_of(case), env=environment(PYTHONHASHSEED=seed))
                    for seed in ("0", "1", "4242", "random")}
            self.assertEqual(runs, {(case["exit"], case["stdout"].encode(), b"")}, case["id"])

    def test_unknown_content_is_never_echoed(self):
        sentinel = "INERT-SENTINEL-7Q"
        seg = {"data": [65, 5, 250], "end": 360, "slot": 5, "start": 300, "stream": "A"}
        good = {"keep": 1, "segments": [seg], "streams": ["A"]}
        for value in (dict(good, **{sentinel: 1}), dict(good, streams=[sentinel]), dict(good, keep=sentinel),
                      dict(good, segments=[dict(seg, stream=sentinel)]), sentinel,
                      dict(good, segments=[dict(seg, note=sentinel)]), dict(good, segments=[dict(seg, data=[sentinel])])):
            code, out, err = run_cli(["audit"], json.dumps(value).encode())
            self.assertEqual((code, out, err), (2, INVALID, b""))
            self.assertNotIn(sentinel.encode(), out + err)

    def test_no_writes_sockets_or_processes_under_an_audit_hook(self):
        for case in sample_cases():
            proc = subprocess.run([sys.executable, "-B", "-c", AUDITED, *case["args"]],
                                  input=stdin_of(case), capture_output=True, cwd=ROOT,
                                  env=environment(), timeout=TIMEOUT)
            self.assertEqual((proc.returncode, proc.stdout, proc.stderr),
                             (case["exit"], case["stdout"].encode(), b""), case["id"])

    def test_the_audit_hook_itself_catches_a_socket_a_write_and_a_process(self):
        run_line = 'runpy.run_module("recording_audit", run_name="__main__", alter_sys=True)'
        with tempfile.TemporaryDirectory() as base:
            controls = {
                b"socket.__new__": "import socket\nsocket.socket(socket.AF_INET).close()",
                b"open": "open(%r, 'w').close()" % os.path.join(base, "planted.txt"),
                b"subprocess.Popen": "import subprocess\nsubprocess.run([sys.executable, '-c', 'pass'])",
            }
            for event, code in controls.items():
                proc = subprocess.run([sys.executable, "-B", "-c", AUDITED.replace(run_line, code)],
                                      capture_output=True, cwd=ROOT, env=environment(), timeout=TIMEOUT)
                self.assertIn(b"FORBIDDEN", proc.stderr, event)
                self.assertIn(event, proc.stderr)

    def test_read_only_checkout_and_no_temporary_files(self):
        # Permission bits do not stop root from writing, so under root this proves only that nothing changed;
        # the audit-hook test above is what proves that no write is attempted.
        with tempfile.TemporaryDirectory() as base:
            tree = os.path.join(base, "checkout")
            shutil.copytree(ROOT / "recording_audit", os.path.join(tree, "recording_audit"),
                            ignore=shutil.ignore_patterns("__pycache__"))
            scratch = os.path.join(base, "tmp")
            os.mkdir(scratch)
            for folder, dirs, files in os.walk(tree):
                for name in files:
                    os.chmod(os.path.join(folder, name), stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
            for folder, dirs, files in os.walk(tree, topdown=False):
                os.chmod(folder, stat.S_IRUSR | stat.S_IXUSR | stat.S_IRGRP | stat.S_IXGRP)
            before = sorted(os.walk(tree))
            try:
                for case in sample_cases():
                    got = run_cli(case["args"], stdin_of(case), cwd=tree,
                                  env=environment(TMPDIR=scratch, TEMP=scratch, TMP=scratch))
                    self.assertEqual(got, (case["exit"], case["stdout"].encode(), b""), case["id"])
                self.assertEqual(sorted(os.walk(tree)), before)
                self.assertEqual(os.listdir(scratch), [])
            finally:
                for folder, dirs, files in os.walk(tree):
                    os.chmod(folder, stat.S_IRWXU)


if __name__ == "__main__":
    unittest.main()
