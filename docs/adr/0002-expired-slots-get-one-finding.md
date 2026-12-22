# ADR 0002: An expired slot gets at most one finding

Status: accepted for version 0.1.0.

## Context

Once a slot leaves the retention window, the archive should no longer hold it. Its absence is the expected state, so it must not count as a gap. If it is still present, its times and bytes no longer matter to the archive's integrity.

## Decision

- An expired slot that is present gets RETENTION and nothing else.
- An expired slot that is absent gets no finding.
- Expired slots do not count toward `expected` or `verified`.
- A duplicate stream and slot pair is still invalid input, even for an expired slot, because the document would be ambiguous.

## Consequences

The output separates two different problems: data kept too long, and data missing or damaged inside the window. A damaged expired segment shows up only as RETENTION.
