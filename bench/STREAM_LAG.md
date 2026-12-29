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
