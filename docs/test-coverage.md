# Test coverage

88 test methods in 8 files, run with `python3 -B -W always::ResourceWarning -m unittest discover -s tests`.

| File | Methods | What it covers |
|---|---|---|
| test_oracle.py | 2 | the frozen 135-case oracle and its loader |
| test_audit.py | 20 | retention, timestamps, reconciliation, payload bytes and output |
| test_validation.py | 9 | the closed schema and whole-document rejection before any check |
| test_json.py | 8 | strict JSON and Unicode |
| test_cli_io.py | 13 | bounded reading, arguments, input and output failures, interruption |
| test_isolation.py | 6 | parallel runs, hash seeds, no echo, an audit hook on writes, sockets and processes |
| test_demo_docs.py | 24 | demonstrations, their failure handling and the documents |
| test_regressions.py | 6 | non-blocking input and output, and the v0.1.0 audit findings |

Results on the delivered candidate are recorded outside the repository with the exact tree they ran on. A pass count is not a status count: the demo's FINDINGS answers are expected and count as passes. Five tests skip on systems without `/dev/full`.
