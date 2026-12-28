# When every worker uses the wrong API name

## Development experiment after the failed search

All 13 eligible attempts on [Django 14725](REBASE.md) failed the gate.
All ten search arms missed. The public exercise asks for a Boolean
option called `edit_only`. The attempts use different names, including
`can_create` and `allow_new`. Some of them contain useful operations
despite failing at the call boundary. We know the public checks, the
submitted programs and test changes. We saw that a later Django base
had added edit-only support. This is an exposed case. It cannot count
as an improvement in the original five-case comparison.

Test whether a dynamic error can supply a missing operation that is
absent from the source vocabulary. Isolate a keyword rejection from
an actual public test on the unchanged base. Keep just the callable
and unexpected keyword. A failure is an observation, never executable
input. Do not read argument values, a frame's locals, the issue text,
the implementation of the checker or upstream code in the generator.
Test whether the same keyword was rejected by a caller and a callee.

* Search the submitted versions for a new optional Boolean parameter
  on the rejecting function. Look for a parameter assigned to a field
  on a returned object and a read of the same field. Prefer a consistent
  class default and actual field consumer. An instance initializer that
  writes the same field can shadow the change. Use a deterministic order
  derived entirely from these observations and the supplied source.
* Replace the new parameter with the observed keyword. Try preserving
  and reversing its polarity while preserving behavior when omitted.
  Independently try forwarding the value through a calling function that
  also rejected it. Limit edits to the selected donor and new argument
  bindings. No inference, fitted weights, external vocabulary or literal
  project names in the operator.
* Nominate the highest ranked donor only. Try forwarding with both
  polarities, same direction first, then stop. For diagnosis also run
  the direct function alone with both polarities, and the four choices
  on every other eligible donor with an actual option-to-field binding.
  Verify whether a simpler order or leaving out the best donor changes
  the conclusion. Record every proposal, every abstention and all costs.
* Use the same public tasks and historical controls. Seal the public
  outcomes before applying the original 43-test acceptance suite.
  Repeat the selected answer on two fresh Git applications. A separate
  reader gets only the original issue, unmodified project, the required
  keyword and optionality. Have that reader design a SQLite challenge
  without seeing either implementation. Run it on base, reference and
  nominee, repeating reference and nominee. Keep any differences. Check
  the wider roster for identical answers even if those submissions were
  excluded from the original failure pool. An exposed case alone cannot
  justify a new default feature.

[SOAR](https://aidanby.github.io/files/splash2020.pdf) already uses
interpreter feedback to guide API refactoring. [PyTER](https://prl.korea.ac.kr/papers/fse22.pdf)
combines observed and statically inferred types to address Python errors.
[APIfix](https://gaoxiang9430.github.io/papers/APIFix.pdf) learns API
adaptations from examples.
The specific question is whether failed **execution** can resolve a
mismatch between already-written code and its intended callers, with
the original domain checks serving as a backstop. Assuming that opposite
Boolean values mean opposite behavior can be wrong.

## Results

The second proposal passed the five public checks. It passed all **43
Django methods twice** in new checkouts. It matched the upstream answer
on every one of **24 additional SQLite scenarios twice**. The unchanged
base failed the 16 scenarios that supplied an explicit flag. The candidate
and reference have different source and patch identities.

The [frozen operator](https://github.com/nazeeh111/Mosaic/tree/5a564319a713bc7bc58494a63f394cd1d3a3e073)
observed both rejected calls. Four of 13 eligible programs had a new
Boolean switch, a binding to a field on the returned object and a caller
that could forward the keyword. The other nine yielded no proposals.
The highest-ranked donor, `4e529fa9`, checks a class attribute named
`can_create` before saving new objects. The successful proposal binds
`can_create = not edit_only` and forwards `edit_only` through the inline
factory. It keeps the original default when callers omit the flag. The
edit needs one donor and the observed interface. There is no evidence of a
multi-worker requirement here.

Public checks passed out of five follow. Each cell is a separate Git
application and execution. The first two cells on the top row are the
primary search. Fourteen diagnostic trials measure simpler alternatives
and withdrawal of the winning donor.

| Donor | Forward | Forward and reverse | Direct | Direct and reverse |
| --- | ---: | ---: | ---: | ---: |
| `4e529fa9` | 1 | **5** | 1 | 4 |
| `0f33fb0d` | 2 | 2 | 2 | 2 |
| `a0b21fc2` | 2 | 2 | 2 | 2 |
| `89eab052` | 2 | 2 | 2 | 2 |

The direct reversed binding missed inline calls. No alternative donor
reached a public pass. With two forwarding proposals per donor, original
input order needs six proposals for this hit and lexical source ID order
needs four. Trying the reversed polarity first on the same top donor
would save one proposal. The measured order was fixed. A simple rule
that tries all four donors is competitive given eight proposals.

The independent [challenge](fixtures/creation.py) came from a separate
agent that only saw the task, base and requested keyword. It varies the
factory, default or explicit mode, mixed versus new rows and immediate
versus deferred saving. It inspects the returned objects, edits, deletions
and database rows, including a record outside the collection. The
[verifier](verify_keyword.py) also computes the expected rows directly.
Correctness beyond these behaviors is open. For example the driver uses
default primary keys, valid input and no many-to-many relationship.
The challenge is a second implementation of the checks in this project,
without external laboratory replication.

The answer was absent from all **84** programs measured in the original
public comparison. None of the 30 archives reported success. Applying
the declared file from each archive produced 23 changed files, including
the 13 eligible sources. None matched the answer byte-for-byte. None of
the 22 parseable files matched its Python syntax tree. Three patches left
the file unchanged, three did not apply, and one was empty. Missing edits,
unrecorded intermediate states and semantic equivalents remain unknown.

### Cost

Each execution runs a whole suite. Times are seconds on a loaded machine.
The first row includes one base diagnostic and 24.176 seconds of planning.
Every attempted program is charged, including all 15 public failures.

| Stage | Executions | Wall | Checkout | Child CPU |
| --- | ---: | ---: | ---: | ---: |
| Diagnostic and two proposals | 3 | 82.353 | 0 | 3.225 |
| Remaining diagnostics | 14 | 219.903 | 0 | 13.294 |
| Django nominee and repeat | 2 | 85.298 | 79.095 | 4.060 |
| SQLite including controls and repeats | 5 | 143.892 | 292.636 | 6.228 |
| All new measurements | 24 | 531.446 | 371.731 | 26.808 |

The measured new work totals **903.177 wall seconds** including checkout.
The original pool and controls were reused. Original 13 public candidate
calls took 220.318 seconds. The 15 historical base, donor and positive
Django evaluations took another 881.946 seconds. This excludes unmeasured
driver startup, regenerating the plan for validation, data preparation
and the original workers' time and price. Child CPU excludes planning and
checkout. No models were called during recovery. The method was developed
with knowledge of the exposed failure. These results cannot measure
out-of-sample lift, total end-to-end cost or market leadership.

## Reproduce

The [archive](results/keyword.json.gz) contains all trials, timing,
identities and SQLite observations. No project checkout is needed for the
first command. The second rebuilds the successful patch on the original
donor using four verified byte replacements and checks all 30 submissions.
It runs Git and the Python standard library only. Follow the
[primary preparation](REBASE.md#reproduce) for pinned inputs. Use Python
3.14 for matching `ast.dump` hashes and a fresh export location.

```sh
python3 -B -m bench.verify_keyword
python3.14 -B -m bench.verify_keyword --data work --export work/rebuilt-14725.patch
```

To execute the study again, use a fresh data directory with the pinned
Django interpreter and dependencies. Set `MOSAIC_BENCH_DATA` to its
absolute path. Run the following with [reviewed code in isolation](../SECURITY.md).
Inspect the generated patches before executing them. The scripts at
`5a56431` contain the measured search and test drivers. Use current main
for verification.

```sh
python3 -B -m bench.fresh_pool --download
python3 -B -m bench.keyword_study prepare
# Inspect the patches in "$MOSAIC_BENCH_DATA/fresh/keyword".
python3 -B -m bench.keyword_study public
python3 -B -m bench.keyword_study grade
python3 -B -m bench.keyword_study challenge
python3 -B -m bench.verify_keyword --data "$MOSAIC_BENCH_DATA" \
  --pack "$MOSAIC_BENCH_DATA/fresh/keyword" \
  --record "$MOSAIC_BENCH_DATA/recount.json.gz"
```

The benchmark operator is experimental. It adds no implicit behavior
to the installed CLI.
