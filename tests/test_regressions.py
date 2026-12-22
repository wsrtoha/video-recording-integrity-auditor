"""Regression tests for behavior that an audit found untested or wrong."""
import importlib.util
import os
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from support import ROOT, answer, command, document, environment, segment

VALID = document(("A",), 2, [segment("A", 4), segment("A", 5)])


class AuditRegressions(unittest.TestCase):
    def test_non_blocking_input_waits_for_data_instead_of_failing(self):
        # Carried from an earlier repository's audit: a non-blocking input pipe with no data yet must not make
        # the first read fail with EAGAIN. The program waits for the input instead of exiting 3.
        read_end, write_end = os.pipe()
        os.set_blocking(read_end, False)
        try:
            proc = subprocess.Popen(command(["audit"]), stdin=read_end, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, cwd=ROOT, env=environment())
        finally:
            os.close(read_end)
        try:
            time.sleep(0.3)
            os.write(write_end, VALID[:40])
            time.sleep(0.1)
            os.write(write_end, VALID[40:])
        except BrokenPipeError:
            pass
        finally:
            os.close(write_end)
        try:
            out, err = proc.communicate(timeout=20)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.communicate()
        self.assertEqual((proc.returncode, out, err), (0, answer("CLEAN", 2, 2), b""))


if __name__ == "__main__":
    unittest.main()



class Audit16Regressions(unittest.TestCase):
    """Findings from the v0.1.0 author audit. Each test failed on the tree before its fix."""

    def test_a_parent_directory_component_cannot_route_through_a_link(self):
        with tempfile.TemporaryDirectory() as base:
            os.makedirs(os.path.join(base, "real", "sub"))
            os.mkdir(os.path.join(base, "home"))
            os.symlink(os.path.join("..", "real", "sub"), os.path.join(base, "home", "link"))
            for target in (os.path.join(base, "home", "link", "..", "escaped"), os.path.join(base, "home", "..", "out")):
                proc = subprocess.run([sys.executable, "-B", "demo/run_demo.py", "--output", target], cwd=ROOT,
                                      capture_output=True, env=environment(), timeout=120)
                self.assertEqual((proc.returncode, proc.stdout), (2, b""), target)
            self.assertEqual(sorted(os.listdir(base)), ["home", "real"])
            self.assertEqual(os.listdir(os.path.join(base, "real")), ["sub"])

    def test_a_non_blocking_output_waits_for_room_instead_of_failing(self):
        read_end, write_end = os.pipe()
        os.set_blocking(write_end, False)
        filled = 0
        try:
            while True:
                filled += os.write(write_end, b"x" * 4096)
        except BlockingIOError:
            pass
        proc = subprocess.Popen(command(["audit"]), stdin=subprocess.PIPE, stdout=write_end, stderr=subprocess.PIPE,
                                cwd=ROOT, env=environment())
        os.close(write_end)
        try:
            proc.stdin.write(VALID)
            proc.stdin.close()
            time.sleep(0.5)
            received = b""
            while len(received) < filled:
                received += os.read(read_end, 65536)
            rest = b""
            while True:
                chunk = os.read(read_end, 65536)
                if not chunk:
                    break
                rest += chunk
            err = proc.stderr.read()
            code = proc.wait(timeout=20)
        finally:
            proc.stderr.close()
            os.close(read_end)
            if proc.poll() is None:
                proc.kill()
                proc.wait()
        self.assertEqual((code, (received + rest)[filled:], err), (0, answer("CLEAN", 2, 2), b""))

    def test_a_failed_summary_write_leaves_no_output_directory(self):
        if not os.path.exists("/dev/full"):
            self.skipTest("no /dev/full on this platform")
        with tempfile.TemporaryDirectory() as base:
            target = os.path.join(base, "out")
            with open("/dev/full", "wb") as full:
                proc = subprocess.run([sys.executable, "-B", "demo/run_demo.py", "--output", target], cwd=ROOT,
                                      stdout=full, stderr=subprocess.PIPE, env=environment(), timeout=120)
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(os.listdir(base), [])

    def test_an_interrupted_demo_exits_130_quietly(self):
        spec = importlib.util.spec_from_file_location("run_demo_regression", ROOT / "demo" / "run_demo.py")
        runner = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(runner)
        with mock.patch.object(runner, "build", side_effect=KeyboardInterrupt), mock.patch.object(sys, "stdout"):
            try:
                code = runner.main([])
            except KeyboardInterrupt:
                code = "raised"
        self.assertEqual(code, 130)

    def test_failed_writes_open_no_file(self):
        if not os.path.exists("/dev/full"):
            self.skipTest("no /dev/full on this platform")
        from test_isolation import AUDITED
        with open("/dev/full", "wb") as full:
            proc = subprocess.run([sys.executable, "-B", "-c", AUDITED, "audit"], input=VALID, stdout=full,
                                  stderr=subprocess.PIPE, cwd=ROOT, env=environment(), timeout=20)
        self.assertEqual((proc.returncode, proc.stderr), (3, b""))
