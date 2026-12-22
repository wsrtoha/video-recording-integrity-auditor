# video-recording-integrity-auditor

An offline audit of an invented recording archive. A catalog can list every expected segment and still hold damaged bytes or wrong times. A segment can also be missing on purpose: once its retention window has passed, its absence is expected, and keeping it is the finding. This lab shows both with runnable examples.

Version 0.1.0. Python 3.11 to 3.13, standard library only, Linux. No video is read or decoded. Every stream, time and byte is invented, and the audit uses no clock, file, network or process.

## Quick start

From the repository root:

```
python3 -B -m recording_audit audit < demo/inputs/T06.json
```

Output:

```
{"expected":6,"findings":[{"code":"RETENTION","slot":1,"stream":"A"},{"code":"GAP","slot":5,"stream":"A"},{"code":"TIMESTAMP","slot":3,"stream":"B"},{"code":"HASH_MISMATCH","slot":3,"stream":"B"}],"status":"FINDINGS","verified":4}
```

The exit code is 1. The archive selects streams B and A and keeps the last three slots of each. Slot A1 is past retention but still present. Slot A5 is missing. Slot B3 has reversed times and empty bytes, so it fails both checks. The other four retained slots are verified.

## Input

One UTF-8 JSON document of at most 8192 bytes with exactly three keys:

| Key | Values |
|---|---|
| `streams` | a non-empty array of distinct stream letters, `A` or `B`, in any order |
| `keep` | an integer from 1 to 6: how many of the latest slots are retained |
| `segments` | an array of 0 to 12 objects, each with exactly `stream` (a selected stream), `slot` (0 to 5), `start` and `end` (0 to 360) and `data` (0 to 16 integers from 0 to 255) |

Each stream and slot pair may appear only once, even outside retention. Integers must be JSON integer tokens of at most three digits. `-0` counts as 0, and `4.0`, `true` or `"4"` are rejected. At most four containers may be nested. Any invalid part rejects the whole document before any check runs.

## What the audit checks

Times are seconds on a relative six-minute timeline. Each selected stream has six scheduled one-minute slots: slot s covers 60*s up to, but not including, 60*(s+1). The audit instant is 360, and the archive keeps the last `keep` slots, from slot 6 - `keep` to slot 5. See [docs/timeline-and-retention.md](docs/timeline-and-retention.md).

The audit visits stream A before B and each stream's slots in increasing order:

| Slot | Present | Finding |
|---|---|---|
| expired | yes | RETENTION, and no other check |
| expired | no | none: deleted on schedule |
| retained | no | GAP |
| retained | yes | TIMESTAMP if start or end differs from the scheduled interval, then HASH_MISMATCH if the bytes differ from the reference |

A slot can carry both TIMESTAMP and HASH_MISMATCH. A retained slot counts as verified only when both checks pass. A missing or broken slot never shifts the match for later slots, because every segment is matched by its own stream and slot.

The reference bytes for a slot are three octets: the ASCII code of the stream letter, the slot number and 255 minus the slot number. The program builds them itself and compares their SHA-256 digest with the digest of the submitted bytes. It never accepts a digest from the input. This is a fixed teaching fixture: equal digests show that two short byte strings are equal, not that a recording is authentic. See [ADR 0001](docs/adr/0001-reference-generated-not-supplied.md).

## Output

One line of compact JSON with sorted keys on standard output. Standard error stays empty.

| Exit | Status | Content |
|---|---|---|
| 0 | CLEAN | no findings |
| 1 | FINDINGS | at least one finding |
| 2 | USAGE | the arguments were not exactly `audit`; input is not read |
| 2 | INVALID | the input was too large, not strict JSON, or outside the schema |
| 3 | IO_ERROR | reading input or writing the answer failed; the line is written when it can be |
| 130 | none | interrupted (Ctrl-C); nothing further is written |

CLEAN and FINDINGS carry exactly four keys. `expected` counts retained slots across the selected streams, and `verified` counts retained slots with no finding. `findings` is an ordered list of objects with `stream`, `slot` and `code`, and `status` is CLEAN or FINDINGS. No bytes or digests appear in the output, and the program never echoes input.

## Architecture

```mermaid
flowchart LR
    cli["cli: arguments must be exactly audit"] -->|other arguments| usage["USAGE, exit 2, input not read"]
    cli --> read["boundedio: read at most 8193 bytes"]
    read --> decode["strictjson: one strict JSON document, at most 4 levels"]
    decode --> schema["schema: closed streams, keep and segments"]
    schema --> audit["audit: reference schedule, retention cutoff, timestamps, SHA-256 of reference and submitted bytes"]
    ref["reference: slot s is 60*s to 60*(s+1), bytes are stream letter, s, 255 - s"] --> audit
    audit --> render["render: one sorted JSON line, CLEAN exit 0 or FINDINGS exit 1"]
    read -->|over 8192 bytes| invalid["INVALID, exit 2"]
    decode -->|not strict JSON| invalid
    schema -->|outside the schema| invalid
    cli -.->|read or write failure| ioerr["IO_ERROR, exit 3"]
    cli -.->|Ctrl-C| stop["exit 130, no output"]
```

`schema.py` validates the document. `audit.py` builds the reference schedule and bytes and compares them with the validated segments. `cli.py` reads, decides and writes once.

## Demonstration

```
python3 -B demo/run_demo.py
```

This runs eight labeled scenarios, T01 to T08, through the real command and checks each output line and exit code. Six of them are expected to end with FINDINGS and exit 1. The committed results are in `demo/results/`. See [docs/demo-guide.md](docs/demo-guide.md).

## Testing

```
python3 -B -W always::ResourceWarning -m unittest discover -s tests
python3 tests/privacy_scan.py --self-test
python3 tests/privacy_scan.py
```

The credential gate needs `detect-secrets` 1.5.0: `python3 tests/credential_gate.py` and `python3 tests/credential_gate.py --unfiltered`. The tests run the 135 frozen acceptance cases and the additional checks listed in [docs/requirements-to-tests.md](docs/requirements-to-tests.md).

## Layout

- `recording_audit/`: the program (`boundedio`, `strictjson`, `schema`, `audit`, `render`, `cli`).
- `demo/`: eight invented archives, their expected answers and the committed results.
- `tests/`: the frozen oracle, the additional checks, the privacy scan and the credential gate.
- `docs/`: timeline and retention, threat boundaries, decisions, requirements to tests, test coverage, limitations, demo guide and review history.

## Provenance

This is personal work. The implementation is AI-assisted: an AI model wrote the code, tests and documents from a written specification, and the author directed and checked the work. Every stream, slot, time and byte is invented. No footage, recorder, camera, video management system or site was used or modeled. Review by a second AI provider had not happened when this candidate was built.

## License

Apache License 2.0. See `LICENSE`.
