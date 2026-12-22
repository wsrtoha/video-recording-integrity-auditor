# ADR 0001: The reference is generated, never supplied

Status: accepted for version 0.1.0.

## Context

The audit compares each retained segment's bytes with what the slot should contain. If the expected value came from the input, a caller could submit damaged bytes together with a matching digest, and the check would pass.

## Decision

The program generates the reference itself, from the stream letter and slot number alone: three octets, the ASCII code of the letter, the slot and 255 minus the slot. It computes the SHA-256 digest of the reference and of the submitted bytes with `hashlib` and compares the two digests. The input has no field for a digest, and the program never hashes JSON text.

## Consequences

- A caller cannot make a damaged slot pass by supplying a digest.
- The reference is public and fixed, so it is not a secret and not a trust anchor. It demonstrates where a trusted reference would sit in a real design, not how to obtain one.
- Comparing digests of three-byte values gives the same answer as comparing the bytes. The digest step is there to show the shape of a real check.
