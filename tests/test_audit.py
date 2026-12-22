"""Time, retention, reconciliation, payload and output rules. Every expectation is written out by hand.

Most checks call the command-line flow in process (cli.decide) for speed; a sample also runs the real program.
"""
import hashlib
import io
import itertools
import json
import random
import unittest
from unittest import mock

from recording_audit import audit, cli
from support import answer, document, run_cli, segment


def decide(raw):
    return cli.decide(["audit"], io.BytesIO(raw).read)


class Retention(unittest.TestCase):
    def test_all_six_retention_boundaries(self):
        full = [segment("A", s) for s in range(6)]
        expired = {1: [0, 1, 2, 3, 4], 2: [0, 1, 2, 3], 3: [0, 1, 2], 4: [0, 1], 5: [0], 6: []}
        for keep, slots in expired.items():
            out = answer("FINDINGS" if slots else "CLEAN", keep, keep, [("A", s, "RETENTION") for s in slots])
            self.assertEqual(decide(document(("A",), keep, full)), (1 if slots else 0, out), keep)

    def test_the_first_retained_slot_is_checked_and_the_one_before_is_not(self):
        damaged = [segment("A", 3, data=[]), segment("A", 4, end=200)]
        self.assertEqual(decide(document(("A",), 2, damaged)),
                         (1, answer("FINDINGS", 2, 0, [("A", 3, "RETENTION"), ("A", 4, "TIMESTAMP"), ("A", 5, "GAP")])))
        self.assertEqual(decide(document(("A",), 3, damaged)),
                         (1, answer("FINDINGS", 3, 0, [("A", 3, "HASH_MISMATCH"), ("A", 4, "TIMESTAMP"),
                                                       ("A", 5, "GAP")])))

    def test_expired_corrupted_data_is_only_a_retention_finding(self):
        raw = document(("A",), 1, [segment("A", 0, start=360, end=0, data=[1, 2]), segment("A", 5)])
        self.assertEqual(decide(raw), (1, answer("FINDINGS", 1, 1, [("A", 0, "RETENTION")])))

    def test_an_absent_expired_slot_is_not_a_gap(self):
        self.assertEqual(decide(document(("A", "B"), 1, [segment("A", 5), segment("B", 5)])), (0, answer("CLEAN", 2, 2)))


class Reconciliation(unittest.TestCase):
    def test_adjacent_gaps_are_reported_one_by_one(self):
        self.assertEqual(decide(document(("A",), 4, [segment("A", 5)])),
                         (1, answer("FINDINGS", 4, 1, [("A", 2, "GAP"), ("A", 3, "GAP"), ("A", 4, "GAP")])))

    def test_simultaneous_faults_come_in_fixed_order(self):
        raw = document(("B",), 1, [segment("B", 5, start=301, end=360, data=[66, 5])])
        self.assertEqual(decide(raw), (1, answer("FINDINGS", 1, 0, [("B", 5, "TIMESTAMP"), ("B", 5, "HASH_MISMATCH")])))

    def test_each_endpoint_counts_and_reversed_or_equal_times_are_findings(self):
        for start, end in ((301, 360), (300, 359), (360, 300), (300, 300), (0, 360)):
            raw = document(("A",), 1, [segment("A", 5, start=start, end=end)])
            self.assertEqual(decide(raw), (1, answer("FINDINGS", 1, 0, [("A", 5, "TIMESTAMP")])), (start, end))

    def test_a_healthy_slot_after_damage_is_still_verified(self):
        raw = document(("A",), 3, [segment("A", 3, data=[0]), segment("A", 4), segment("A", 5)])
        self.assertEqual(decide(raw), (1, answer("FINDINGS", 3, 2, [("A", 3, "HASH_MISMATCH")])))

    def test_a_missing_slot_does_not_shift_later_matches(self):
        raw = document(("A",), 4, [segment("A", 2), segment("A", 4), segment("A", 5)])
        self.assertEqual(decide(raw), (1, answer("FINDINGS", 4, 3, [("A", 3, "GAP")])))

    def test_swapped_segments_with_equal_durations_fail_on_both_checks(self):
        four, five = segment("A", 4), segment("A", 5)
        swapped = [dict(four, slot=5), dict(five, slot=4)]
        self.assertEqual(decide(document(("A",), 2, swapped)),
                         (1, answer("FINDINGS", 2, 0, [("A", 4, "TIMESTAMP"), ("A", 4, "HASH_MISMATCH"),
                                                       ("A", 5, "TIMESTAMP"), ("A", 5, "HASH_MISMATCH")])))

    def test_stream_a_comes_before_b_whatever_the_order_given(self):
        segs = [segment("B", 5, data=[]), segment("A", 5, data=[])]
        out = (1, answer("FINDINGS", 2, 0, [("A", 5, "HASH_MISMATCH"), ("B", 5, "HASH_MISMATCH")]))
        for streams in (("A", "B"), ("B", "A")):
            for order in (segs, segs[::-1]):
                self.assertEqual(decide(document(streams, 1, order)), out)

    def test_any_permutation_of_segments_gives_the_same_bytes(self):
        segs = [segment("A", 1), segment("A", 3, end=1), segment("B", 4, data=[66]), segment("B", 5), segment("A", 5)]
        out = (1, answer("FINDINGS", 6, 2, [("A", 1, "RETENTION"), ("A", 3, "TIMESTAMP"), ("A", 4, "GAP"),
                                            ("B", 3, "GAP"), ("B", 4, "HASH_MISMATCH")]))
        for order in itertools.permutations(segs):
            self.assertEqual(decide(document(("B", "A"), 3, order)), out)

    def test_an_unselected_stream_is_not_audited(self):
        self.assertEqual(decide(document(("B",), 1, [segment("B", 5)])), (0, answer("CLEAN", 1, 1)))


class Payload(unittest.TestCase):
    def test_reference_bytes_come_from_stream_and_slot_only(self):
        self.assertEqual(audit.expected_octets("A", 0), bytes([65, 0, 255]))
        self.assertEqual(audit.expected_octets("B", 5), bytes([66, 5, 250]))
        raw = document(("A",), 1, [segment("A", 5, data=[66, 5, 250])])
        self.assertEqual(decide(raw), (1, answer("FINDINGS", 1, 0, [("A", 5, "HASH_MISMATCH")])))

    def test_sha256_runs_over_the_reference_and_the_submitted_bytes(self):
        seen = []
        real = hashlib.sha256

        def recording(data=b""):
            seen.append(bytes(data))
            return real(data)

        with mock.patch.object(audit.hashlib, "sha256", recording):
            decide(document(("B",), 1, [segment("B", 5, data=[9, 8, 7])]))
        self.assertEqual(sorted(seen), sorted([bytes([66, 5, 250]), bytes([9, 8, 7])]))

    def test_every_byte_position_matters(self):
        for position in range(3):
            for delta in (1, 255):
                data = [65, 5, 250]
                data[position] = (data[position] + delta) % 256
                raw = document(("A",), 1, [segment("A", 5, data=data)])
                self.assertEqual(decide(raw), (1, answer("FINDINGS", 1, 0, [("A", 5, "HASH_MISMATCH")])), data)

    def test_payload_lengths(self):
        for data in ([], [65], [65, 5, 250, 0], [65, 5, 250] + [0] * 13):
            raw = document(("A",), 1, [segment("A", 5, data=data)])
            self.assertEqual(decide(raw), (1, answer("FINDINGS", 1, 0, [("A", 5, "HASH_MISMATCH")])), len(data))
        self.assertEqual(decide(document(("A",), 1, [segment("A", 5, data=[65, 5, 250] + [0] * 14)]))[0], 2)

    def test_the_program_end_to_end_on_a_sample(self):
        raw = document(("A", "B"), 2, [segment("A", 4), segment("A", 5, data=[65, 5, 251]), segment("B", 5)])
        self.assertEqual(run_cli(["audit"], raw),
                         (1, answer("FINDINGS", 4, 2, [("A", 5, "HASH_MISMATCH"), ("B", 4, "GAP")]), b""))


class Output(unittest.TestCase):
    def test_verified_plus_affected_retained_slots_equals_expected(self):
        rng = random.Random(16)
        for _ in range(400):
            streams = rng.choice([("A",), ("B",), ("A", "B"), ("B", "A")])
            keep = rng.randint(1, 6)
            slots = [(s, n) for s in streams for n in range(6)]
            chosen = rng.sample(slots, rng.randint(0, min(12, len(slots))))
            segs = []
            for s, n in chosen:
                kind = rng.randrange(4)
                segs.append(segment(s, n, end=0 if kind == 1 else None, data=[] if kind == 2 else None))
            code, out = decide(document(streams, keep, segs))
            body = json.loads(out)
            affected = {(f["stream"], f["slot"]) for f in body["findings"] if f["code"] != "RETENTION"}
            self.assertEqual(body["verified"] + len(affected), body["expected"])
            self.assertEqual(body["expected"], keep * len(streams))
            self.assertEqual(code, 0 if body["status"] == "CLEAN" else 1)
            self.assertEqual(sorted(body), ["expected", "findings", "status", "verified"])

    def test_no_bytes_or_digests_ever_appear(self):
        data = [7, 7, 7, 7, 7, 7, 7, 7]
        _, out = decide(document(("A",), 1, [segment("A", 5, data=data)]))
        self.assertNotIn(b"7,7", out)
        self.assertNotIn(hashlib.sha256(bytes(data)).hexdigest().encode(), out)
        self.assertNotIn(hashlib.sha256(bytes([65, 5, 250])).hexdigest().encode(), out)
        self.assertEqual(out, answer("FINDINGS", 1, 0, [("A", 5, "HASH_MISMATCH")]))


if __name__ == "__main__":
    unittest.main()
