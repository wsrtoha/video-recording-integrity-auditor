# Demonstration guide

## Run it

From a fresh checkout, at the repository root:

```
python3 -B demo/run_demo.py
python3 -B demo/run_demo.py --output demo-results
```

The second form writes `results.json` and `summary.md` into a new directory. Choose a location you control. The runner rejects existing destinations, `..` components and symbolic links in parent directories. It checks the parents before creating the directory, so another process could change the path between those steps. If a write fails or the run is interrupted, check for partial output. Cleanup can fail. Compare the files from a successful run with the committed copies.

```
diff -u demo/results/results.json demo-results/results.json
diff -u demo/results/summary.md demo-results/summary.md
```

## The eight scenarios

| Case | Scenario | Input | Expected answer |
|---|---|---|---|
| T01 | Two retained slots, both healthy | stream A, keep 2, slots 4 and 5 correct | CLEAN, 2 of 2 verified, exit 0 |
| T02 | A retained slot is missing | stream A, keep 2, only slot 5 | GAP at A4, exit 1 |
| T03 | An expired slot is still present | stream A, keep 2, slots 3, 4 and 5 correct | RETENTION at A3, 2 of 2 verified, exit 1 |
| T04 | A segment ends one second early | stream A, keep 2, slot 5 ends at 359 | TIMESTAMP at A5, exit 1 |
| T05 | Bytes reordered in a retained slot | stream A, keep 2, slot 4 bytes reversed | HASH_MISMATCH at A4, exit 1 |
| T06 | Expiry, gap, timestamp and bytes together | streams B and A, keep 3 | RETENTION at A1, GAP at A5, TIMESTAMP and HASH_MISMATCH at B3, 4 of 6 verified, exit 1 |
| T07 | Full retention, twelve healthy slots | streams B and A, keep 6, all slots correct | CLEAN, 12 of 12 verified, exit 0 |
| T08 | Nothing recorded for the one retained slot | stream B, keep 1, no segments | GAP at B5, exit 1 |

The inputs are in `demo/inputs/`. The expected exit codes and exact output lines are in `demo/scenarios.json`. They equal the frozen acceptance cases with the same IDs, and the runner never derives them from the program.

## Reading the summary

Status is what the program answered. Check says whether that answer was the expected one. Six scenarios are expected to end with FINDINGS and exit 1. Each of those is a PASS when the line and exit code match. A FAIL means the program gave a different line, exit code or standard error than expected, and the runner exits 1.

## Diagnosis

- `the output directory must not exist yet`: choose a new directory name.
- `the output path must not use .. or pass through a symbolic link`: use a path without `..` whose parent directories are real directories.
- `cannot write the output directory`: the parent directory is missing or not writable, or a write failed. Check the destination before retrying.
