# Replaying two fixes with pytest

Mosaic can discover pytest tests, including parameterized cases, and
track the lines each test reaches in the files being edited. This
[controlled exercise](pytest_workflow.py) uses a real upstream
[Boltons commit](https://github.com/mahmoud/boltons/commit/6270b5e35ed902859df6188970eec5bee5ab73d1)
and its parent. Two human changes in `iterutils.py` are reversed to
create a failing base. Each input restores exactly one of them. The
tests and the other files stay identical to the fixed commit.

| Version | Checks passed | Failure |
| --- | ---: | --- |
| Both edits reversed | 56 / 58 | Falsey key and key call count |
| First input | 57 / 58 | Falsey key |
| Second input | 57 / 58 | Key call count |
| First proposal and two confirmations | 58 / 58 | None |

The exported Git patch reproduced the **exact upstream file bytes**.
The [receipt](results/pytest-workflow.json) records eight processes for
recovery, including two line profiles, 317.5 seconds in tests and
324.8 seconds elapsed under high host load. This excludes discovery,
initialization, input capture and audit. Pytest 9.1.1 ran the original
test module. The fixture uses deliberately separable edits.
It provides no estimate of the frequency of such repairs in failed
agent runs. Git merge could also combine these changes.

## Reproduce

Use a virtual environment at the repository root.

```sh
python3 -m pip install '.[pytest]'
python3 -B -m bench.pytest_workflow fetch
```

Review the six upstream files in `work/pytest-workflow/project` and
the two versions in `one` and `two` before running code. In a disposable
environment without credentials, run

```sh
python3 -B -m bench.pytest_workflow run
```

The driver invokes discovery, initialization, two snapshot imports,
recovery with a one-proposal budget and offline decision replay. It
applies the patch with Git and checks its digest against the fixed
revision. Read `work/pytest-workflow/result.json`. Use a new `--root`
on both commands to repeat from scratch. An existing clone with both
revisions may be supplied using `--repo`.
