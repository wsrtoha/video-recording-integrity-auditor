"""The audit: a reference schedule built by the program itself, compared with the validated segments.

Times are relative seconds. Each selected stream has six one-minute slots; slot s covers [60*s, 60*(s+1)).
The audit instant is 360, and only the last `keep` slots (6 - keep to 5) are retained. Expected payload bytes
come from the stream letter and slot number alone, never from the submitted data. SHA-256 compares two short
byte strings here: it checks fixture equality, not authenticity.
"""
import hashlib

from .schema import SLOTS, STREAMS

SLOT_SECONDS = 60
AUDIT_INSTANT = SLOT_SECONDS * SLOTS


def expected_octets(stream, slot):
    """The reference payload for one slot: [ASCII code of the stream letter, slot, 255 - slot]."""
    return bytes((ord(stream), slot, 255 - slot))


def scheduled_interval(slot):
    return SLOT_SECONDS * slot, SLOT_SECONDS * (slot + 1)


def bytes_match(stream, slot, data):
    return hashlib.sha256(expected_octets(stream, slot)).digest() == hashlib.sha256(data).digest()


def run(streams, keep, segments):
    """Return the result object for a validated archive."""
    findings = []
    expected = verified = 0
    first_retained = SLOTS - keep
    for stream in (s for s in STREAMS if s in streams):
        for slot in range(SLOTS):
            present = segments.get((stream, slot))
            if slot < first_retained:
                if present is not None:
                    findings.append({"stream": stream, "slot": slot, "code": "RETENTION"})
                continue
            expected += 1
            if present is None:
                findings.append({"stream": stream, "slot": slot, "code": "GAP"})
                continue
            start, end, data = present
            clean = True
            if (start, end) != scheduled_interval(slot):
                findings.append({"stream": stream, "slot": slot, "code": "TIMESTAMP"})
                clean = False
            if not bytes_match(stream, slot, data):
                findings.append({"stream": stream, "slot": slot, "code": "HASH_MISMATCH"})
                clean = False
            verified += clean
    return {"status": "FINDINGS" if findings else "CLEAN", "expected": expected, "verified": verified,
            "findings": findings}
