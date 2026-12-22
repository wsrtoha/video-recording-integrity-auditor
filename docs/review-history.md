# Review history

## v0.1.0 author checks before delivery

The author ran a mutation spot-check that changed the program in 16 places. Fourteen changes failed the suite. Two survived because they cannot change behavior. Allowing 13 segments changes nothing, since a thirteenth segment must repeat a stream and slot pair, which is already invalid. Allowing four-digit integers changes nothing either, since every such value is outside every allowed range.

A separate, read-only audit pass by the same AI tooling, run by the author, reported the items below. Each behavior item was reproduced first, and its test in `tests/test_regressions.py` failed on the tree before the change.

| Item | Change |
|---|---|
| The demo runner checked ancestors after normalizing the path, so `link/../out` reached the directory behind a symbolic link | A `..` component in the output path is now refused before anything else. `test_a_parent_directory_component_cannot_route_through_a_link` |
| A non-blocking standard output failed with exit 3 when the pipe was full, although non-blocking input already waited | The program now waits for room. `test_a_non_blocking_output_waits_for_room_instead_of_failing` |
| After a failed write, the program opened the null device, which contradicted "opens no file" | That step was not needed, since nothing is buffered, and is removed. `test_failed_writes_open_no_file` |
| The demo left its new output directory behind when the summary could not be written, and Ctrl-C during the scenarios printed a traceback | The directory is removed on that failure, and an interrupt exits 130 quietly. `test_a_failed_summary_write_leaves_no_output_directory`, `test_an_interrupted_demo_exits_130_quietly` |
| Rules that survived code changes: the demo's checks of the output line and of empty standard error, completion of short writes, waiting on non-blocking input and output, and the three-digit integer limit | Each now has a test that fails when the rule is removed. |
| The isolation hook's negative control planted only a socket | It now also plants a file write and a child process. |
| The CI provenance step could fail before the demo directory existed | It creates the directory first. |

Not changed: `detect-secrets` is pinned by version, not by hash, as in the earlier repositories of this series. The demo checks for symbolic links before it creates the directory, so a link swapped in between those two steps is not caught. The runner is a local tool, and the limit is recorded here.

No review by a second AI provider had happened when this candidate was built.
