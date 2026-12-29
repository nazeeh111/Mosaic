# Does an incomplete Redis edit contain its own repair?

## Conditions fixed before native replay

The [multilingual archive](CROSS_LANGUAGE.md) includes ten priced
trajectories with more than one applicable non-base tree. Four Java
and Ruby cases and three PHP cases already have native studies.
The next case is Redis 13338, the only C case with two applicable
versions. Its [trajectory metadata](results/multilingual.json)
reports 60 or more seconds of observed work, two distinct non-base
programs and a small finite edit space. Earlier archive work measured
structural availability and reported failures. We have read the issue
description, file scope and counts. This is a selected example.
The other two multi-state cases are Go projects, currently unscored.

* Use the pinned Redis base and only the `src/t_stream.c` edits
  imported by Mosaic from that archived job. No new model calls and
  no other worker programs. Retain the original roster, terminal and
  intermediate labels and reported costs. Review candidate bytes
  before compiling. A setup problem is an indeterminate result.
* Test real group lag and entries-read via the prepared Redis server
  in a private temporary directory. Use no TCP listener. Avoid a
  system installation. The public checks follow the two scenarios
  from the issue. Deliver two items out of four, delete the third
  item either alone or after deleting both delivered items. Check
  that lag is unknown with a hole, and reaches zero with four read
  after consuming the final entry. Include the initial lag and a
  no-deletion control. Do not change these checks to favor a patch.
* Compare the terminal only, selection over the whole job, adaptive,
  paired, additive, whole unions, seeded random and crossover. Use
  seed 378 and a cap of 12 additional programs, charging reduction.
  Seal each answer before comparison. Check base, inputs, proposals
  and every compatible additional tree afterwards against the
  upstream regression tests where available, plus separate scenarios
  varying the number and identity of deleted and delivered entries.
  Include no-deletion cases. Collect the reference observations from
  the upstream repair in distinct processes under the same settings.
  Repeat any success with a fresh checkout.
* Charge each procedure its full set of executed programs, including
  the base and failed probes. Separate reusable setup, build time and
  checking time. Count the reported API calls and estimated dollars
  once per original job. The timestamp span cannot supply an exact
  end-to-end generation latency. Distinguish selection from a new
  result and count the failed searches even if every procedure misses.
* If the tested code cannot express a repair, use the same executable
  evidence to diagnose the minimum remaining behavior. Any intervention
  after unsealing the verification data is a separate development study.

## Driver checkpoint

The trajectory reports 38 API calls, about $1.50 and a 410.86 second
span between recorded events. Both edited implementations applied.
The three source edits give eight compatible programs including the
base. These are structural counts before scoring.

The base checkout compiled but the host would not bind a private
socket. The [native fixture](fixtures/stream_driver.c) runs before
listener initialization and uses pipes only. It delegates each command
to Redis's own command implementations. It has no network listener.
The base failed the upstream Tcl regression. Five of the eight public
observations failed and all 76 separate scenarios ran. These are base
checks. Candidate and reference evaluation followed this initial checkpoint.

The [comparison](stream_replay.py) requires the existing
[trajectory](multilingual.json), a trusted Redis source build, a C
compiler, Make and Tcl. Run in a disposable environment. Review
source and diffs before compiling. Preserve the output folder if a
measurement is interrupted.

```sh
python3 -B -m bench.multilingual
python3 -B -m bench.stream_replay --fetch
python3 -B -m bench.stream_replay --compile
python3 -B -m bench.stream_replay
```

## What survived independent checks

The two versions came from **one** archived job. The earlier version
passed five public checks and the terminal passed seven. Both failed
the upstream Tcl regression and differed from the historical repair
on 12 of 76 scenarios. The union of the three edits was the only one
of eight compatible programs to pass the eight checks, pass the Tcl
regression and match the historical repair on all 76 scenarios. It
did so twice. We checked the eight program identities separately by
reapplying the nonoverlapping changes in the recorded Git output.

Every scenario in that comparison began with a prior delivery.
Inspection of the historical fix suggested testing deletion before
the first delivery. We wrote down the follow-up before executing it.
A separate build reproduced the first results. With zero prior
deliveries we tried streams of three and five items, two delivery
limits and seven deletion patterns. **The union regressed on 8 of 28
new scenarios**, twice. The terminal version and base agreed with the
reference on all 28. This is an exposed follow-up to the
[original protocol](https://github.com/nazeeh111/Mosaic/tree/e9468989fc99ce866ec15abb749c29d4e0860a6b).

### An executable counterexample

The numbers below identify subsets of three edits. A value of five
selects the first and third. Seven selects all three. Run the
[source-free verifier](verify_stream.py) on the
[recorded observations](results/redis-13338.json.gz).

```sh
python3 -B -m bench.verify_stream
python3 -B -m bench.verify_stream --mask 5       # exit 1, prefix-hole
python3 -B -m bench.verify_stream --mask 7       # exit 1, before-first
python3 -B -m bench.verify_stream --reference    # exit 0
```

These commands check recorded results. They run no database. The
verifier recounts deliveries, comparisons, repetitions, query orders,
charges, the closest programs and a conflict of minimum size. Native
compilation, independent source reconstruction and decision replay ran
locally. The original private build paths inside the record are archival
metadata. The public commands above replace them for observation replay.

* Deliver two of four entries and delete the first three. The terminal
  version misses the required unknown lag. The union handles it.
* Create a group, add three entries and delete the first before any
  delivery. The terminal version correctly gives lag two. The union
  reports unknown. Reducing the stream to **two** entries also exposes
  the discrepancy, with expected lag one. Deleting the sole entry
  gave lag zero in all three fresh runs. We tried these three lengths.

With the first new discrepancy added to the original eight obligations,
each of the two conflicting checks passes separately. None of the
eight tested programs passes both. The terminal version needs just
the first behavior while preserving its eight passes. The union
needs just the second. This is a minimum for this finite space only.

### Costs and misses

All times are measured seconds. The two values in each time column
give elapsed time and CPU time. Validation charges checks on the
base and relevant inputs, plus two fresh evaluations of any nominee.
It includes search time. We charged each strategy every program it
needed, including misses and reduction. Strategies shared observations.

| Strategy | First hit | Extra programs | Search | Through validation |
| --- | ---: | ---: | ---: | ---: |
| Terminal | Miss | 0 | 142.86 / 6.04 | 229.11 / 11.91 |
| Select | Miss | 0 | 185.22 / 8.89 | 313.80 / 17.72 |
| Adaptive | 1 | 2 | 272.55 / 14.62 | 490.96 / 29.29 |
| Paired | 1 | 2 | 271.86 / 14.62 | 490.27 / 29.29 |
| Additive | 1 | 2 | 271.69 / 14.61 | 490.10 / 29.29 |
| Whole union | 1 | 2 | 272.03 / 14.62 | 490.43 / 29.29 |
| Random | 2 | 3 | 320.81 / 17.72 | 539.22 / 32.39 |
| Crossover | 2 | 3 | 320.71 / 17.71 | 539.11 / 32.38 |

All six methods that made proposals found the same union. The simple
whole union tied adaptive search. Neither selection method succeeded.
No method satisfied the stronger contract. Generation reported 38 API
calls and $1.503735. The 410.86-second event span omits any time
outside the log. Recovery made zero model calls. Machine cost in dollars
and complete generation latency are unknown.

Of 399.61 seconds for eight public evaluations, 396.80 went to building
and linking. Two reference executions took 82.86 seconds and nine gate
executions 385.01. Including preparation, compilation and overhead,
the first run took 1,348.17 elapsed and 97.13 CPU seconds summed over
three shell stages. The second checkout took 1,028.82 elapsed and 74.22
CPU seconds, including eleven evaluations. Diagnosis and three fresh
witness runs added 194.75 elapsed and 11.80 CPU seconds. Some stages
overlapped on a shared host. Do not sum the rows as end-to-end latency.

## A separate comparison before another repair attempt

The original runner has finished. The only passing combination in
the first evaluation missed cases added after the historical repair
was inspected. Keep both evaluations. The next attempt may learn
from both, so neither counts as a new test.

A separate agent was given only the task statement and the interface
to the offline command driver. It prepared additional bounded scenarios.
The file SHA-256 is
`69b28cefad831502a2dc91a3f4584d1c629275ad3bcb5a191f41679d0949c286`.
At registration we verified the digest without opening its contents.
Freeze any candidate identity and search outcome before inspecting
the new inputs. Use fresh processes, no listeners, and compare those
inputs with the upstream repair. Preserve missing, differing and
unstable responses. Charge build and verification separately. This is
a same-project holdout, without external replication.
