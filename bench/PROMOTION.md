# Recovering an operation by changing the representation

## An exposed experiment on SymPy 20438

An implicit Cartesian product and its four explicit pairs denote the
same finite set. In the [original comparison](EXPANSION.md) five of
18 submissions passed all six public checks yet all 18 failed the
historical suite. The [observation study](OBSERVATIONS.md) separates a
worker's questions from true assertions. We read the issue, inspected
the base and submitted edits, knew the failures and the names of the
five upstream tests and inspected early base and submission observations.
The new proposal is development work on a disclosed failure.

Julia's [conversion and promotion rules](https://docs.julialang.org/en/v1/manual/conversion-and-promotion/)
and [type-directed repair](https://www.cs.yale.edu/homes/piskac/papers/2015ReinkingPiskacWinston.pdf)
suggest an alternative to merging edits. Find a conversion proposed in
one failed implementation. A different failed implementation shows how
to call a method on the converted value. Yet another proposes an
override in the appropriate class. Check that all three agree on names,
roles and a common receiver type. For related multimethods already
defined for two like pairs of types, try the missing mixed pair by
converting one operand and dispatching again. A conversion can return
the original object. Only delegate after checking the resulting type.
This is a source-level proposal, with no claim of a new theory of
type promotion or a proof that conversions preserve meaning.

Freeze this comparison before generating new programs. Require a
candidate to satisfy the six original checks, intersection symmetry,
simplified equality on the example and an explicit finite rewrite equal
to the Cartesian product. The last two are additional development
obligations drawn from the original issue and elementary set semantics.
A printed output alone supplies no labels. Report disagreements with
the historical solution even if our added obligations are stronger.

1. Check all submitted programs and the base. Keep failures, execution
   errors and timing. Compare selection, Mosaic's default adaptive
   strategy, greedy, whole-patch union, random, and three-way merging.
   Allow eight distinct new programs per search with seed 378.
2. Try a guarded conversion with the observed override and both missing
   directions of a matching binary dispatch. Compare to using only
   the conversion, only the added method or only the added dispatch
   along with the conversion. Separately retain just the first donor's
   complete subset handlers and conversion, then add the mixed
   dispatch to that informed baseline. This tests whether the other
   submissions were necessary. Score the first public hit. Assess all
   specified ablations even after a hit and charge them separately.
3. Select on public behavior. Lock the selected program identities
   before any new upstream evaluation. Measure against the five existing
   regression methods and independently written finite set comparisons,
   twice on accepted programs, with both base and upstream controls.
   The extra checker was written by another agent from the statement
   and unchanged source only. Its author reported the base behavior,
   including strict containment failures. We have not run it on any
   candidate or the reference. The pre-formatting checker digest is
   `741301d9fd869ca248587694344b13efb8fff708bffd1d5802e8d794d3425b29`.
4. Distinguish wrong answers, no decisions and errors. A failure on
   stronger requirements remains a failure on those requirements.
   Compare the selected implementation files against all 30 submission
   archives. Keep missing and inapplicable inputs visible.

This tests one transfer in an exposed task. No additional model call
is allowed to propose or select code during the recovery. The work of
writing the algorithm and its checks is outside that boundary. The
original workers' total cost and latency remain unknown.

## Results

**Zero of three nominated programs passed the historical tests.** Each
passed all nine public checks and then failed two of five upstream
methods in two fresh processes. We sealed [57 public program
measurements](results/promotion-search.json.gz) at
[5e28a8a](https://github.com/nazeeh111/Mosaic/tree/5e28a8a06e31f4482acc2a3e07097e85019ec423)
before running the extra grades. None of the 18 inputs passed the
symbolic equality example. Only one converted the product to an
explicit finite set.

The [proposal rule](promotion.py) found three roles in three different
submissions. One supplied a representation change. A second tried to
use the result for a subset check in the wrong class. A third showed
where to put this check. Completing the mixed comparisons and adding
the guarded method produced `8ad9bbe8`. The strongest informed control
found a different patch, `3a9ac8f0`, from the conversion provider alone,
with the same measured outcomes. Greedy search combined two existing
file versions into `b31ab8e1` on its first proposal.

| Search | Additional programs | Public pass | Search seconds | Search CPU seconds |
| --- | ---: | --- | ---: | ---: |
| Select | 0 | No | 484.88 | 39.56 |
| Adaptive | 8 | No | 737.54 | 58.29 |
| Whole unions | 8 | No | 719.08 | 57.82 |
| Random | 8 | No | 754.60 | 58.51 |
| Three-way merge | 8 | No | 699.95 | 56.82 |
| Greedy | 1 | Yes | 540.63 | 42.91 |
| Joint transfer | 1 | Yes | 530.65 | 42.20 |
| Transfer without mixed comparisons | 1 | No | 527.98 | 42.22 |
| Transfer without override | 1 | No | 522.12 | 41.76 |
| Provider method only | 1 | No | 513.74 | 41.72 |
| Provider plus its own subset handlers | 1 | No | 516.57 | 41.85 |
| Previous row plus mixed comparisons | 1 | Yes | 517.66 | 41.86 |

These are charges for a method run alone, including the base, submitted
programs and planning. We charged each transfer its complete proposal
generation cost. Shared observations were physically measured once.
The runner made zero model calls. The 57 test runs took 1,489.31
elapsed and 119.85 child CPU seconds. The three public setups added
56.14 elapsed seconds. Input preparation had already taken 40.52
seconds. Recreating the nominations for inspection took 66.05 seconds.
[Reapplying all 30 archives](results/promotion-roster.json.gz) and
checking the reconstruction took 235.21 seconds. Three archives had
no complete comparable application across the four files. None of the
27 comparable trees matched a nomination. A match outside those files
or in another archive remains possible.

### What the public checks missed

Each nomination failed `test_Eq` and errored in `test_issue_19378`.
An implicit product and an interval must compare unequal. Simplifying
an equality of finite sets with a symbolic member also reached a
method missing on a complement. The historical repair passed all five
tests. It did not implement the explicit rewrite requested by our
stronger public contract. Counting it as a failure on the original
issue would be misleading.

We ran a [separate Python observer](fixtures/product_panel.py). A second
agent wrote the comparisons from the issue and the unchanged base.
The published wrapper takes explicit source and dependency paths.
The syntax trees of its functions and the base output match the
original observer. It compares Python sets of tuples using all four
subset and superset relations, equality and simplified equality,
in both directions. Each row below represents 198 cases times 12
observations. Repeated trials returned identical tables.

| Program | Correct decisions | Wrong decisions | No decision | Exceptions | Explicit rewrites |
| --- | ---: | ---: | ---: | ---: | ---: |
| Base | 810 | 18 | 1,152 | 396 | 0/9 |
| Historical repair | 2,340 | 36 | 0 | 0 | 0/9 |
| Joint transfer | 2,304 | 36 | 18 | 18 | 9/9 |
| Single provider with mixed comparisons | 2,304 | 36 | 18 | 18 | 9/9 |
| Greedy | 1,701 | 103 | 405 | 167 | 9/9 |

The greedy change treated inclusion in one direction as equality on
67 proper subsets. All nominees and the historical patch also made
36 wrong strict comparisons. All nine equal pairs are represented in
different ways, so a structural inequality test succeeds even though
the sets have the same members. Equal pairs cannot be proper subsets
or proper supersets. This defect is outside the five-method upstream
criterion. The remaining 18 errors and 18 unevaluated comparisons for
both transfers came from equality with the empty set.

These finite integer examples share values and implementations. They
are neither independent samples nor evidence about large, symbolic or
infinite products. Converting a Cartesian product can require space
proportional to the product of its factor sizes. The proposed operator
remains experimental and is excluded from the default harness.

The [17 evaluation runs](results/promotion-grades.json.gz) cost 737.30
elapsed and 40.80 child CPU seconds. Shared controls accounted for
207.74 elapsed seconds. Including the two rounds of upstream and
observer checks, and excluding shared preparation, the search and
evaluation charges were 720.37 seconds for the joint transfer, 686.87
for the single-provider alternative and 711.26 for greedy. These are
sums of stages on one loaded machine. The original generation cost
and latency are unknown.

### Reproduce

Run `python3 -B -m bench.verify_promotion` to check the decisions,
charges, complete Cartesian panel and repeated grades offline.
After [preparing the archives](EXPANSION.md#calibration-and-replay),
`python3 -B -m bench.rebuild_promotion "$MOSAIC_BENCH_DATA"` reassembles
all six variants and the greedy splice independently of the search.
Use Python 3.14.7 for syntax digests. Add `--out` with an empty directory
to export the patches for inspection.

For a new run, start from the [observation inputs](OBSERVATIONS.md#repeat)
with `D` pointing at the prepared pool. Use the historical dependency
directory and `MOSAIC_BENCH_PYTHON` pointing to Python 3.11.15. Inspect
the source changes in a disposable environment. For exact historical
replay, run the search at `309fd7b` and grade at `5e28a8a`.

```sh
P=$(mktemp -d)
python3 -B -m bench.promotion_search prepare --pool "$D" --out "$P"
# Inspect the six patches in "$P/review" and all "$D/review" inputs.
for phase in inputs moves compare
do
  python3 -B -m bench.promotion_search "$phase" --pool "$D" --out "$P" || exit 1
done
python3 -B -m bench.verify_promotion --file "$P/promotion-search.json.gz" --grades "$P/fresh.json.gz"
```

The grading code reads the sealed `bench/results/promotion-search.json.gz`.
In a separate disposable source export, place your verified seal there
before starting the following commands. Keep the original pinned
measurements intact for comparison.

```sh
G=$(mktemp -d)
python3 -B -m bench.promotion_grade prepare --pool "$D" --out "$G"
# Inspect the independently regenerated nominations under "$G/review".
for phase in control upstream panel
do
  python3 -B -m bench.promotion_grade "$phase" --pool "$D" --out "$G" || exit 1
done
python3 -B -m bench.verify_promotion --file "$P/promotion-search.json.gz" --pack "$G" --grades "$P/fresh.json.gz"
```
