"""Input limits, argument handling and input/output failures."""
import os
import subprocess
import tempfile
import time
import unittest
from unittest import mock

from recording_audit import boundedio, cli
from support import INVALID, USAGE, answer, document, command, environment, ROOT, run_cli, segment

IO_ERROR = answer("IO_ERROR")


def wait_until_reading(pid, limit=10.0):
    """Wait until the child is blocked in read() on descriptor 0, so the interrupt cannot land during start-up.

    Uses /proc/PID/syscall where Linux exposes it (read is syscall 0 on x86-64 and 63 on arm64). Where it is
    not readable, the test falls back to a fixed one-second pause.
    """
    path = "/proc/%d/syscall" % pid
    deadline = time.monotonic() + limit
    while time.monotonic() < deadline:
        try:
            with open(path, encoding="ascii") as handle:
                parts = handle.read().split()
        except OSError:
            break
        if len(parts) >= 2 and parts[0] in ("0", "63") and parts[1] == "0x0":
            return
        time.sleep(0.01)
    time.sleep(1.0)


class RecordingReader:
    """Fake input that records every size requested."""

    def __init__(self, chunks, endless=False):
        self.chunks = list(chunks)
        self.endless = endless
        self.requests = []
        self.offset = 0

    def __call__(self, n):
        self.requests.append((self.offset, n))
        if self.chunks:
            chunk = self.chunks.pop(0)[:n]
        else:
            chunk = b"x" * n if self.endless else b""
        self.offset += len(chunk)
        return chunk


class BoundedRead(unittest.TestCase):
    def test_no_byte_past_8193_is_ever_requested(self):
        for chunks, endless in (([], True), ([b"a"] * 9000, False), ([b"b" * 8000, b"c" * 8000], False),
                                ([b"d" * 8193], False), ([b" " * 8192], False)):
            reader = RecordingReader(chunks, endless)
            try:
                data = boundedio.read_bounded(reader)
            except boundedio.InputTooLarge:
                data = None
            with self.subTest(chunks=len(chunks), endless=endless):
                self.assertTrue(all(n >= 1 and offset + n <= 8193 for offset, n in reader.requests))
                self.assertLessEqual(reader.offset, 8193)
                if data is not None:
                    self.assertLessEqual(len(data), 8192)

    def test_exactly_8192_bytes_is_read_completely_and_8193_is_refused(self):
        self.assertEqual(len(boundedio.read_bounded(RecordingReader([b"x" * 8192]))), 8192)
        with self.assertRaises(boundedio.InputTooLarge):
            boundedio.read_bounded(RecordingReader([b"x" * 4096, b"x" * 4097]))

    def test_wrong_arguments_never_touch_input(self):
        def refuse(_n):
            raise AssertionError("input was read")
        for args in ([], ["--help"], ["audit", "x"], ["run"], ["Audit"], ["audit", ""], ["-B", "audit"], ["help"]):
            self.assertEqual(cli.decide(args, refuse), (2, USAGE))


class ChildProcessLimits(unittest.TestCase):
    def _popen(self, args, **kwargs):
        kwargs.setdefault("stdin", subprocess.PIPE)
        kwargs.setdefault("stdout", subprocess.PIPE)
        kwargs.setdefault("stderr", subprocess.PIPE)
        return subprocess.Popen(command(args), cwd=ROOT, env=environment(), **kwargs)

    def _finish(self, proc, timeout=20):
        try:
            out, err = proc.communicate(timeout=timeout)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.communicate()
        return proc.returncode, out, err

    def test_wrong_arguments_answer_with_input_left_open(self):
        proc = self._popen(["run"])
        try:
            code = proc.wait(timeout=20)
            out, err = proc.stdout.read(), proc.stderr.read()
        finally:
            for stream in (proc.stdin, proc.stdout, proc.stderr):
                stream.close()
            if proc.poll() is None:
                proc.kill()
                proc.wait()
        self.assertEqual((code, out, err), (2, USAGE, b""))

    def test_oversize_input_is_refused_without_waiting_for_end_of_input(self):
        proc = self._popen(["audit"])
        try:
            proc.stdin.write(b" " * 9000)
            proc.stdin.flush()
            code = proc.wait(timeout=20)
            out, err = proc.stdout.read(), proc.stderr.read()
        finally:
            for stream in (proc.stdin, proc.stdout, proc.stderr):
                try:
                    stream.close()
                except BrokenPipeError:
                    pass
            if proc.poll() is None:
                proc.kill()
                proc.wait()
        self.assertEqual((code, out, err), (2, INVALID, b""))

    def test_short_writes_are_completed_and_a_failure_mid_line_stops_quietly(self):
        line = b'{"status":"INVALID"}\n'
        written = []

        def one_byte(fd, data):
            written.append(bytes(data[:1]))
            return 1

        with mock.patch.object(cli.os, "write", one_byte), mock.patch.object(cli, "decide", return_value=(2, line)):
            self.assertEqual(cli.main(["audit"]), 2)
        self.assertEqual(b"".join(written), line)
        calls = []

        def fail_after_five(fd, data):
            calls.append(len(data))
            if len(calls) > 5:
                raise BrokenPipeError()
            return 1

        with mock.patch.object(cli.os, "write", fail_after_five), mock.patch.object(cli, "decide", return_value=(2, line)):
            self.assertEqual(cli.main(["audit"]), 3)
        self.assertEqual(len(calls), 6)

    def test_a_non_blocking_read_waits_on_select_instead_of_spinning(self):
        reads = iter([BlockingIOError(), b"[]", b""])
        waits = []

        def read(fd, n):
            item = next(reads)
            if isinstance(item, Exception):
                raise item
            return item

        with mock.patch.object(cli.os, "read", read), mock.patch.object(cli.select, "select",
                                                                       lambda r, w, x: waits.append((r, w)) or (r, w, x)):
            self.assertEqual(cli.decide(["audit"], cli._read_stdin), (2, INVALID))
        self.assertEqual(waits, [([0], [])])

    def test_a_full_non_blocking_output_waits_on_select(self):
        outcomes = iter([BlockingIOError(), None])
        waits, written = [], []

        def write(fd, data):
            item = next(outcomes)
            if isinstance(item, Exception):
                raise item
            written.append(bytes(data))
            return len(data)

        with mock.patch.object(cli.os, "write", write), mock.patch.object(cli.select, "select",
                                                                         lambda r, w, x: waits.append((r, w)) or (r, w, x)):
            cli._write_all(1, b"line\n")
        self.assertEqual((waits, written), ([([], [1])], [b"line\n"]))

    def test_failing_read_exits_3_with_io_error_on_stdout(self):
        read_end, fd = os.pipe()
        os.close(read_end)
        try:
            proc = self._popen(["audit"], stdin=fd)
            code, out, err = self._finish(proc)
        finally:
            os.close(fd)
        self.assertEqual((code, out, err), (3, IO_ERROR, b""))

    def test_failing_write_exits_3_and_writes_nothing_more(self):
        if not os.path.exists("/dev/full"):
            self.skipTest("no /dev/full on this platform")
        for args, stdin in ((["run"], b""), (["audit"], document(("A",), 2, [segment("A", 4), segment("A", 5)])), (["audit"], b"[]")):
            with open("/dev/full", "wb") as full:
                proc = self._popen(args, stdin=subprocess.PIPE, stdout=full)
                code, _, err = self._finish_with_input(proc, stdin)
            self.assertEqual((code, err), (3, b""), (args, stdin))

    def test_early_closed_pipe_exits_3_without_traceback(self):
        read_end, write_end = os.pipe()
        os.close(read_end)
        try:
            proc = self._popen(["audit"], stdin=subprocess.PIPE, stdout=write_end)
        finally:
            os.close(write_end)
        code, _, err = self._finish_with_input(proc, b"[]")
        self.assertEqual((code, err), (3, b""))

    def test_both_outputs_failing_still_exits_3(self):
        if not os.path.exists("/dev/full"):
            self.skipTest("no /dev/full on this platform")
        with open("/dev/full", "wb") as full:
            proc = subprocess.run(command(["audit"]), input=b"[]", stdout=full, stderr=full, cwd=ROOT,
                                  env=environment(), timeout=20)
        self.assertEqual(proc.returncode, 3)

    def _finish_with_input(self, proc, data):
        try:
            _, err = proc.communicate(input=data, timeout=20)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.communicate()
        return proc.returncode, None, err

    def test_interrupt_during_a_blocked_read_ends_quickly_and_quietly(self):
        proc = self._popen(["audit"])
        try:
            wait_until_reading(proc.pid)
            proc.send_signal(2)
            code = proc.wait(timeout=10)
            out, err = proc.stdout.read(), proc.stderr.read()
        finally:
            for stream in (proc.stdin, proc.stdout, proc.stderr):
                stream.close()
            if proc.poll() is None:
                proc.kill()
                proc.wait()
        self.assertEqual((code, out, err), (130, b"", b""))


if __name__ == "__main__":
    unittest.main()
