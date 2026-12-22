# Security

## What this tool is

An offline lab. It reads at most 8193 bytes from standard input and writes one line to standard output. It opens no file, socket or process, reads no clock or environment variable for policy and keeps no state between runs.

## What it is not

It is not a video tool, a recorder client, a forensic instrument or an integrity service. It reads no media and decodes nothing. Its SHA-256 comparison checks that two short invented byte strings are equal. That is not evidence that any recording is authentic, complete or unaltered, and the reference bytes are public by design. See [ADR 0001](docs/adr/0001-reference-generated-not-supplied.md) and [docs/threat-boundaries.md](docs/threat-boundaries.md).

A CLEAN answer describes this invented archive only.

## Handling of untrusted input

- Input is capped at 8192 bytes. The program never asks for more than 8193 bytes in total.
- Decoding is strict: one JSON document, no duplicate keys, no non-finite numbers, no unpaired surrogates and at most four nested containers, counted before the parser runs.
- Numbers stay as source text until the schema check, which converts only integer tokens of at most three digits. Longer digit strings and fractions are rejected without conversion.
- The whole document is validated before any check runs. The audit never takes a reference value from the input: expected times and bytes come from the slot and stream alone.
- Output never contains input bytes, digests, paths, environment values or tracebacks.

## Reporting a problem

Open an issue in this repository. Please do not include real footage, recorder or camera details, site names, account names or logs in a report. Use invented examples like the ones in `demo/inputs/`.
