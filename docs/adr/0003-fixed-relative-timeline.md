# ADR 0003: A fixed relative timeline, no clock

Status: accepted for version 0.1.0.

## Context

Retention depends on "now". Reading a clock would make answers change from run to run and would tie the lab to time zones and real schedules.

## Decision

The timeline is fixed: six one-minute slots per stream on relative seconds 0 to 360, with the audit instant at 360. `keep` selects the retained slots. The program reads no clock and no time zone.

## Consequences

Every answer is a pure function of the input bytes, so the frozen acceptance cases and the demonstrations reproduce exactly. Real retention policies, clock skew, overlapping segments and variable segment lengths are not modeled.
