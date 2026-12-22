# Known limitations

These are deliberate limits of version 0.1.0.

| ID | Limitation |
|---|---|
| invented-data-only | Every stream, slot, time and byte is invented. Nothing here reads video or describes a real system. |
| fixture-equality-only | SHA-256 compares two short byte strings. It shows fixture equality, not authenticity or integrity of media. |
| relative-time-only | Times are relative seconds on a fixed six-minute timeline. No clock, time zone or real schedule is used. |
| fixed-schedule | Two streams, six one-minute slots each, one segment per slot. Variable lengths, overlaps, partial segments and recovery are not modeled. |
| open-writer | The program reads until end of input or until 8193 bytes have arrived. A writer that never closes its end and sends fewer bytes keeps the program waiting. |
| startup | Ctrl-C (SIGINT) after the program's modules have loaded ends it with exit 130 and no further output. An interrupt in the first moments, before that, is handled by Python itself: the process may end killed by the signal or with exit 1 and a traceback. If standard input or output is a directory, Python stops before the program starts, with exit 1 and its own message. |
| partial-write | A response can exceed 1 KB. When all 12 retained slots fail both checks, the output contains 24 findings. A full pipe, blocking or not, can make the program wait indefinitely for space. If a write fails, the program exits 3 and writes nothing more, so a reader may have received part of the line. Check the exit code. |
| platform | Tested on Linux only. Tests that use `/dev/full` are skipped on systems without it. |
