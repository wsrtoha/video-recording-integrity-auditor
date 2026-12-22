"""The closed input schema: the whole document is validated before any audit step."""
import io
import json
import unittest
from unittest import mock

from recording_audit import audit, cli, schema, strictjson
from support import INVALID, answer, document, run_cli, segment

GOOD = document(("A",), 2, [segment("A", 4), segment("A", 5)])


def decide(raw):
    return cli.decide(["audit"], io.BytesIO(raw).read)


class Schema(unittest.TestCase):
    def assertInvalid(self, raw):
        self.assertEqual(decide(raw), (2, INVALID), raw)

    def test_root_keys_and_types(self):
        self.assertEqual(decide(GOOD), (0, answer("CLEAN", 2, 2)))
        for raw in (b"{}", b"[]", b'"x"', b"0", b"null",
                    GOOD.replace(b'"keep":2,', b"", 1), GOOD.replace(b'"keep":2,', b'"keep":2,"extra":1,', 1),
                    GOOD.replace(b'"streams":["A"]', b'"streams":"A"', 1),
                    GOOD.replace(b'"segments":[', b'"segments":{"x":[', 1)):
            self.assertInvalid(raw)

    def test_streams(self):
        for streams in (b"[]", b'["A","A"]', b'["C"]', b'["a"]', b'[1]', b'[null]', b'["A",["B"]]', b'["AB"]'):
            self.assertInvalid(GOOD.replace(b'"streams":["A"]', b'"streams":' + streams, 1))
        self.assertEqual(decide(GOOD.replace(b'"streams":["A"]', b'"streams":["B","A"]', 1))[0], 1)

    def test_keep(self):
        for keep in (b"0", b"7", b"-1", b'"2"', b"2.0", b"2e0", b"true", b"null", b"0002"):
            self.assertInvalid(GOOD.replace(b'"keep":2', b'"keep":' + keep, 1))
        self.assertEqual(decide(GOOD.replace(b'"keep":2', b'"keep":6', 1))[0], 1)

    def test_segment_fields(self):
        cases = {
            b'"slot":4': (b'"slot":6', b'"slot":-1', b'"slot":"4"', b'"slot":4.0', b'"slot":true'),
            b'"start":240': (b'"start":361', b'"start":-1', b'"start":1000', b'"start":null'),
            b'"end":300': (b'"end":361', b'"end":-60', b'"end":[300]'),
            b'"stream":"A"': (b'"stream":"B"', b'"stream":"C"', b'"stream":65'),
            b'"data":[65,4,251]': (b'"data":[256]', b'"data":[-1]', b'"data":[1.0]', b'"data":[true]', b'"data":"AEb"',
                                   b'"data":[' + b",".join([b"0"] * 17) + b"]", b'"data":{}'),
        }
        for good, bads in cases.items():
            for bad in bads:
                self.assertInvalid(GOOD.replace(good, bad, 1))
        for missing in (b'"data":[65,4,251],', b'"end":300,', b'"slot":4,', b'"start":240,'):
            self.assertInvalid(GOOD.replace(missing, b"", 1))
        self.assertInvalid(GOOD.replace(b'"data":[65,4,251],', b'"data":[65,4,251],"note":0,', 1))

    def test_minus_zero_is_zero_and_three_digits_is_the_limit(self):
        raw = document(("A",), 6, [segment("A", 0, start=0)]).replace(b'"start":0', b'"start":-0', 1)
        self.assertEqual(json_status(decide(raw)), "FINDINGS")
        self.assertEqual(decide(raw), decide(document(("A",), 6, [segment("A", 0)])))
        with self.assertRaises(schema.InvalidInput):
            schema._int(strictjson.JsonInt("0360"), 0, 360)
        self.assertEqual(schema._int(strictjson.JsonInt("999"), 0, 9999), 999)
        for text in ("1000", "-1000"):
            with self.assertRaises(schema.InvalidInput):
                schema._int(strictjson.JsonInt(text), -9999, 9999)
        with self.assertRaises(schema.InvalidInput):
            schema._int(strictjson.JsonInt("9" * 5000), 0, 360)

    def test_duplicate_stream_and_slot_is_invalid_even_when_expired(self):
        self.assertInvalid(document(("A",), 1, [segment("A", 0), segment("A", 0, data=[])]))
        self.assertInvalid(document(("A",), 2, [segment("A", 5), segment("A", 5)]))
        self.assertEqual(decide(document(("A", "B"), 1, [segment("A", 5), segment("B", 5)]))[0], 0)

    def test_segment_count_limit(self):
        twelve = [segment(s, n) for s in "AB" for n in range(6)]
        self.assertEqual(decide(document(("A", "B"), 6, twelve)), (0, answer("CLEAN", 12, 12)))
        self.assertInvalid(document(("A", "B"), 6, twelve + [segment("A", 0)]))

    def test_an_invalid_last_segment_rejects_everything_before_any_audit(self):
        bad_last = document(("A",), 2, [segment("A", 4), segment("A", 5, data=[])]).replace(b'"data":[]', b'"data":[999]')
        with mock.patch.object(audit, "run", side_effect=AssertionError("audited")):
            self.assertInvalid(bad_last)
            self.assertInvalid(document(("A",), 2, [segment("A", 4), segment("A", 6)]))

    def test_the_real_program_rejects_without_echo(self):
        self.assertEqual(run_cli(["audit"], GOOD.replace(b'"stream":"A"', b'"stream":"Zz9"', 1)), (2, INVALID, b""))


def json_status(result):
    return json.loads(result[1])["status"]


if __name__ == "__main__":
    unittest.main()
