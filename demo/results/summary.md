# Demonstration summary

Each row ran the real command once. Status is the tool's answer; check says whether it matched the expected answer. Findings are listed as stream and slot, then code.

| Case | Scenario | Status | Verified | Findings | Exit | Check |
|---|---|---|---|---|---|---|
| T01 | Two retained slots, both healthy | CLEAN | 2 of 2 | none | 0 | PASS |
| T02 | A retained slot is missing | FINDINGS | 1 of 2 | A4 GAP | 1 | PASS |
| T03 | An expired slot is still present | FINDINGS | 2 of 2 | A3 RETENTION | 1 | PASS |
| T04 | A segment ends one second early | FINDINGS | 1 of 2 | A5 TIMESTAMP | 1 | PASS |
| T05 | Bytes reordered in a retained slot | FINDINGS | 1 of 2 | A4 HASH_MISMATCH | 1 | PASS |
| T06 | Expiry, gap, timestamp and bytes together | FINDINGS | 4 of 6 | A1 RETENTION, A5 GAP, B3 TIMESTAMP, B3 HASH_MISMATCH | 1 | PASS |
| T07 | Full retention, twelve healthy slots | CLEAN | 12 of 12 | none | 0 | PASS |
| T08 | Nothing recorded for the one retained slot | FINDINGS | 0 of 1 | B5 GAP | 1 | PASS |

Checks: 8 PASS, 0 FAIL. Statuses: 2 CLEAN, 6 FINDINGS.

## What the codes mean

- RETENTION: a slot older than the retention window is still in the archive.
- GAP: a slot inside the retention window has no segment.
- TIMESTAMP: a retained segment's start or end differs from its scheduled minute.
- HASH_MISMATCH: a retained segment's bytes differ from the reference bytes for its slot.

## Limitations

- LIMITATION invented-data-only: Every stream, slot, time and byte is invented. Nothing here reads video or describes a real system.
- LIMITATION fixture-equality-only: SHA-256 compares two short byte strings. It shows fixture equality, not authenticity or integrity of media.
- LIMITATION relative-time-only: Times are relative seconds on a fixed six-minute timeline. No clock, time zone or real schedule is used.
