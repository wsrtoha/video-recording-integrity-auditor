# Timeline and retention

## Relative seconds

The archive uses one relative timeline of 360 seconds. There is no date, time zone or wall clock. Slot s of a stream is scheduled from second 60*s up to, but not including, second 60*(s+1). Slot 0 is 0 to 60, and slot 5 is 300 to 360. The audit happens at second 360, the end of the last slot.

A segment's `start` and `end` must equal its slot's scheduled interval exactly. One second early or late, reversed times and equal times are all TIMESTAMP findings, as long as each value is within 0 to 360. A value outside that range makes the whole document invalid instead.

## Retention

`keep` says how many of the latest slots the archive must hold. With `keep` 2, slots 4 and 5 are retained and slots 0 to 3 have expired. The cutoff is the same for every selected stream.

| keep | Retained slots | Expired slots |
|---|---|---|
| 1 | 5 | 0 to 4 |
| 2 | 4, 5 | 0 to 3 |
| 3 | 3 to 5 | 0 to 2 |
| 4 | 2 to 5 | 0, 1 |
| 5 | 1 to 5 | 0 |
| 6 | 0 to 5 | none |

## Gaps versus expiry

A missing retained slot is a GAP: the archive should hold it. A missing expired slot is not a finding: deletion on schedule is the expected state. An expired slot that is still present is a RETENTION finding, because it was kept beyond its window. The audit runs no other check on an expired slot, so its times and bytes never produce a further finding.

## Slot reconciliation

Each segment names its own stream and slot, and the audit looks it up by that pair. It never pairs segments with the schedule by position, so input order, a missing slot or a broken segment cannot shift the match for any other slot. Two segments swapped between slots fail on their own merits: each carries the times and bytes of the other slot.

## Simultaneous findings

A present retained slot gets TIMESTAMP if either endpoint is wrong, then HASH_MISMATCH if its bytes are wrong. Both can appear for the same slot, in that order. Findings are listed stream A first, then stream B, each in slot order, and adjacent findings are never merged. `verified` counts retained slots with no finding, so `verified` plus the number of retained slots with a GAP, TIMESTAMP or HASH_MISMATCH equals `expected`.

## Byte checks, media and authenticity

Each slot's reference bytes are three octets: the ASCII code of the stream letter, the slot number and 255 minus the slot number. The program builds them and compares the SHA-256 digest of those bytes with the digest of the submitted `data`.

This is a byte equality check on a teaching fixture. It does not parse or decode any media format, it does not know what a frame is, and the reference bytes are public. A real archive would need a trusted source for the expected digests, such as values recorded at capture time and protected separately. Equal digests here prove only that the submitted bytes equal the fixed reference.
