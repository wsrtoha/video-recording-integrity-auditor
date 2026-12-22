"""The closed input schema. The whole document is validated before any audit step."""
import re

from .strictjson import JsonInt

STREAMS = ("A", "B")
SLOTS = 6
MAX_SEGMENTS = 12
MAX_DATA = 16
_INT = re.compile(r"-?(?:0|[1-9][0-9]{0,2})")


class InvalidInput(Exception):
    """Valid JSON that is outside the closed schema."""


def _keys(value, keys):
    if not isinstance(value, dict) or set(value) != set(keys):
        raise InvalidInput()


def _int(value, low, high):
    """A JSON integer token of at most three digits, within [low, high]. -0 counts as 0."""
    if not isinstance(value, JsonInt) or not _INT.fullmatch(value.text):
        raise InvalidInput()
    number = int(value.text)
    if not low <= number <= high:
        raise InvalidInput()
    return number


def document(value):
    """Return (streams, keep, segments).

    streams is a tuple of distinct stream letters, keep an integer 1 to 6, and segments a dict that maps
    (stream, slot) to (start, end, data bytes).
    """
    _keys(value, ("streams", "keep", "segments"))
    streams = value["streams"]
    if not isinstance(streams, list) or not streams or not all(isinstance(s, str) and s in STREAMS for s in streams):
        raise InvalidInput()
    if len(set(streams)) != len(streams):
        raise InvalidInput()
    keep = _int(value["keep"], 1, SLOTS)
    records = value["segments"]
    if not isinstance(records, list) or len(records) > MAX_SEGMENTS:
        raise InvalidInput()
    segments = {}
    for record in records:
        _keys(record, ("stream", "slot", "start", "end", "data"))
        stream = record["stream"]
        if not isinstance(stream, str) or stream not in streams:
            raise InvalidInput()
        slot = _int(record["slot"], 0, SLOTS - 1)
        start = _int(record["start"], 0, 360)
        end = _int(record["end"], 0, 360)
        data = record["data"]
        if not isinstance(data, list) or len(data) > MAX_DATA:
            raise InvalidInput()
        octets = bytes(_int(octet, 0, 255) for octet in data)
        if (stream, slot) in segments:
            raise InvalidInput()
        segments[(stream, slot)] = (start, end, octets)
    return tuple(streams), keep, segments
