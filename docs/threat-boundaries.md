# Threat boundaries

| Boundary | Inside | Outside | What the lab does at the boundary |
|---|---|---|---|
| Standard input | the validated document | everything else the caller sends | reads at most 8193 bytes, decodes strictly, validates the whole document before any check, never echoes input |
| Reference | stream letter and slot number | any digest, time or byte value from the input | generates expected times and bytes itself; see ADR 0001 |
| Byte check | two short byte strings | media formats, frames, containers, signatures | compares SHA-256 digests of the reference and the submitted bytes; makes no claim about authenticity |
| Time | relative seconds 0 to 360 | clocks, time zones, real schedules | uses a fixed audit instant; see ADR 0003 |
| Environment | the process | files, sockets, other processes, environment values | opens none of them; an audit-hook test checks this |
| Standard output | one sorted ASCII line | bytes, digests, tracebacks, input text | maps every handled outcome to a status; a failed write exits 3 |

Out of scope: hostile code in the same process, a hostile Python installation, resource exhaustion by the operating system, and any real recording system.
