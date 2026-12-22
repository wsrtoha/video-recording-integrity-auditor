"""Command-line flow: argument check, bounded read, strict decoding, validation, the audit, one write."""
import os
import select

from . import audit, boundedio, render, schema, strictjson

EXIT_CLEAN, EXIT_FINDINGS, EXIT_INVALID, EXIT_IO, EXIT_INTERRUPTED = 0, 1, 2, 3, 130


def decide(args, read):
    """Return (exit code, output bytes). `read(n)` is only called when the arguments are valid."""
    if list(args) != ["audit"]:
        return EXIT_INVALID, render.line({"status": "USAGE"})
    try:
        data = boundedio.read_bounded(read)
        streams, keep, segments = schema.document(strictjson.decode(data))
    except (boundedio.InputTooLarge, strictjson.InvalidJSON, schema.InvalidInput):
        return EXIT_INVALID, render.line({"status": "INVALID"})
    result = audit.run(streams, keep, segments)
    return (EXIT_CLEAN if result["status"] == "CLEAN" else EXIT_FINDINGS), render.line(result)


def _read_stdin(n):
    """Read up to n bytes from standard input, waiting if the descriptor was handed over non-blocking."""
    while True:
        try:
            return os.read(0, n)
        except BlockingIOError:
            select.select([0], [], [])


def _write_all(fd, data):
    """Write every byte, waiting for room if the descriptor was handed over non-blocking."""
    view = memoryview(data)
    while view:
        try:
            written = os.write(fd, view)
        except BlockingIOError:
            select.select([], [fd], [])
            continue
        view = view[written:]


def main(args):
    """Run once. Interruption (Ctrl-C) ends the run with exit 130 and writes nothing further."""
    try:
        try:
            code, output = decide(args, _read_stdin)
        except OSError:
            code, output = EXIT_IO, render.line({"status": "IO_ERROR"})
        try:
            _write_all(1, output)
        except OSError:
            return EXIT_IO
        return code
    except KeyboardInterrupt:
        return EXIT_INTERRUPTED
