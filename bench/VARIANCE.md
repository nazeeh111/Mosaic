# Can another agent tell us which patch to test first?

A review queue often has several nearly identical retries and one
substantially different attempt. A frequent edit could simply reflect
the first agent's habits. Try counting the changes another configuration
also made. Give no extra credit for repeating a change there.

This is **selection**. All suggestions are existing patches. An archived
verdict can tell us how often the first suggestion succeeded. It cannot
authorize a patch for a new checkout.

## Protocol fixed before grading the multilingual choices

Use both public judge samples from Milad Shabani's December 2026
[variance study](https://arxiv.org/abs/2612.47484). Each group represents
five SWE-rebench runs by one configuration on one issue. The study
sampled groups with both passes and failures. Every group stays in,
including missing submissions and groups without another configuration.
This is a deliberately favorable setting for selection. It gives no
estimate of the chance of finding such a group in regular use.

* Develop on 240 Python groups covering 82 issues. We compared hundreds
  of variants using the labels, including a diagnostic with only failing
  peers. Treat all results on this panel as development.
* Test transfer on 240 multilingual groups covering 91 issues. We knew
  the published study, schemas, counts, missingness and anonymous inputs
  before the freeze. Outcomes were available in the public files. We
  withheld the multilingual comparison while choosing this rule. The
  two panels can share agent families. This is a retrospective split,
  without a private leaderboard or independently administered custody.
* Seal scores, complete review orders and an anonymous overlap table
  for **both** panels before grading. The selector reads patch text
  and opaque group and issue identifiers. It ignores the issue prose.
  No test, model, time, success field or patch execution informs a pick.
  Configurations sharing an issue can have similar models or tools.
  No statistical independence between them is assumed.

## One decision

1. Start from the distinct nonempty diffs shown to the judges, sorted
   by SHA-256 of the text. Some shown patches are truncated. Look at
   added and removed lines in source files. The [path heuristic](variance/select.py)
   skips conventional tests, examples, docs and some data files. It
   can misclassify paths or miss nonstandard diffs.
2. Split each changed line into lowercase identifiers, numbers and
   other non-space characters. For every three consecutive tokens,
   record the path, direction of change and those tokens. Repetition
   inside one patch counts once. Never cross a line boundary.
3. **Own** scores a candidate by the sum of its overlap counts with
   each other candidate in the group. **Peer** instead counts the
   candidate's distinct triples observed anywhere in the *other*
   groups for the same issue. Resolve peer ties by own score. Break
   remaining ties by ascending content hash. Without peers the two
   orders coincide.

The primary contrast is **peer minus own** on the first suggestion in
the multilingual panel. Score a displayed choice by the archived mean
outcome of the runs behind it. Weight the 240 groups equally. Report
positive and negative switches, errors and paired 95% percentile
intervals using 10,000 bootstrap draws of whole issues with replacement
(seed 0, recompute the denominator). If the interval covers zero, treat
the direction as unresolved. Other comparisons are descriptive.
Issue clustering keeps dependent decisions together. It cannot remove
selection bias, cross-issue dependence or model familiarity.

### Controls

Compare against all five runs at random, a random nonempty attempt,
largest and smallest patch and the published medoid (most similar to
the others). The latter four use the authors' full-patch results with
ties averaged. Report original order and the mean of original and
reversed presentations for archived GPT-6.2 and Claude Sonnet 5.5
judges, plus the single Claude Opus 4.5 presentation. An invalid or
missing pick gets the five-run mean. No judge is called here.

Compare raw triple count, within-group union, full changed lines,
frequency in peers, pooled frequency and pooled union including siblings.
Also use one patch in total, one per other group, one whole other group,
and unrelated peers from the next issue in sorted digest order (wrap
at the end). Use the first eligible group and patch by digest for small
subsets. Resolve ties as in the [frozen code](variance/select.py).
Separately reconstruct a diagnostic using **only** peers with recorded
zero success. This one uses labels to choose the reference set and must
remain separate from blind selection.

Each judge sees only its own group. Peer uses extra proposals, some
successful, selected under the same mixed-outcome condition. It has
more information. Report both the shared archive price and the price
if procuring all five attempts of every consulted group separately for
each target. Keep missing amounts separate from measured zeros. Report
available generation, token, judge and latency information, selector
runtime and number of first choices that missed. Serial sums of run
times and ideal concurrent maxima are scenarios, not measured service
latency. This design cannot establish savings from deploying a new agent.

### Fixed number of attempts

For every issue with two or more represented configurations, take
every unordered pair. Compare choosing either side with equal probability
and taking all five of its attempts against three from one and two from
the other. Enumerate all 100 subsets per direction. Average directions
equally, then pairs within an issue, then issues equally. Empty attempts
consume budget. Group identical shown candidates within a configuration.
A chosen candidate receives the mean outcome of its selected occurrences,
or zero for no nomination. A peer score uses only the selected proposals
on the opposite side, with own score computed on the candidate's side.
Use content hash then group digest as final tie breaks. Compare pooled
overlap frequency ignoring the configuration boundary, triple count
and an oracle over the sampled runs. Report this separately. Conditioning
on two mixed-outcome groups favors particular retry pools, and equal
run counts can still buy different quantities of compute.

## Replay the nominations

The compressed [review orders](results/variance-multilingual_2026_07.json.gz)
contain hashes and integers. The [overlap table](results/overlap-multilingual_2026_07.json.gz)
counts how many triples occur in each exact subset of an issue's patches.
Each patch has one bit, ordered by group digest then patch digest.
This retains the information needed to recompute decisions with or
without any subset, without retaining actual tokens. The [second
parser](variance/incidence.py) checks the triples, scores and orders
using a separate representation. Lines and the unrelated-issue control
need the original data to remeasure scores.

```sh
python3 -B -m unittest discover -s tests -p test_variance.py -v
# Optional. Download public data into an ignored directory.
python3 -B -m bench.variance.inputs work/variance --fetch
python3 -B -m bench.variance.select work/variance work/variance/freeze
python3 -B -m bench.variance.incidence work/variance work/variance/freeze
```

Omit `--fetch` to require local inputs. All 16 source files have
[byte pins](variance/pins.json). Keep issue text and patch data out
of Git. The commands read the patches as data and never execute them.

## Results

The primary hypothesis failed to transfer. Against retries alone, the
new rule gained 41 first choices and lost 14 during development. On
multilingual issues it gained 30 and lost 33, a **−1.25 percentage
point** change with a paired interval from −8.55 to +6.05 points.
The development change was +11.25 points [5.37, 16.95]. We kept this
rule out of the product. The [frozen comparison](https://github.com/nazeeh111/Mosaic/commit/cba90fa1f287cf383a536561f8f7e6e05c7c76c7)
predates this grade.

| First choice, out of 240 | Python passes | Python misses | Multilingual passes | Multilingual misses |
| --- | ---: | ---: | ---: | ---: |
| Random among all five | 120.2 | 119.8 | 119 | 121 |
| Random nonempty run | 124.17 | 115.83 | 119.15 | 120.85 |
| Largest diff | 137.92 | 102.08 | 124.75 | 115.25 |
| Smallest diff | 91.08 | 148.92 | 103.5 | 136.5 |
| Medoid | 134.53 | 105.47 | 125.5 | 114.5 |
| Own | 150 | 90 | 136 | 104 |
| **Peer** | **177** | **63** | **133** | **107** |
| Changed lines in peers | 174 | 66 | 150 | 90 |
| Triple count only | 147 | 93 | 125 | 115 |
| Own union | 151 | 89 | 134 | 106 |
| Frequency in peers | 171 | 69 | 139 | 101 |
| Pooled frequency | 170 | 70 | 139 | 101 |
| Pooled union | 170 | 70 | 132 | 108 |
| One other patch | 152 | 88 | 136 | 104 |
| One per other group | 159 | 81 | 137 | 103 |
| First other group | 171 | 69 | 140 | 100 |
| Unrelated issue | 150 | 90 | 136 | 104 |
| GPT-6.2, original | 170 | 70 | 177 | 63 |
| GPT-6.2, order average | 172.5 | 67.5 | 174.5 | 65.5 |
| Claude Sonnet 5.5, original | 171 | 69 | 164 | 76 |
| Claude Sonnet 5.5, order average | 176.5 | 63.5 | 165.5 | 74.5 |
| Claude Opus 4.5 | 149 | 91 | 149 | 91 |
| Only known failed peers, diagnostic | 149 | 91 | 115 | 125 |

Fractions are expected outcomes over ties, runs or presentations. All
archived judge choices mapped to valid displayed candidates. Exact lines
look better than tokens on transfer but the improvement over own was
also uncertain [−1.49, +13.19 points]. Against Sonnet's order average,
peer differed by +0.21 points [−6.53, +6.97] on Python and −13.54
[−21.34, −5.71] on multilingual issues. No adjustment for multiple
secondary comparisons. The diagnostic lost substantial ground when
denied successful peers. Repeating the mistakes of other configurations
is a real risk.

The published inputs give 1,156 and 1,189 displayed choices respectively.
87 and 210 end in explicit truncation markers. There are 31 and 1 runs
without a displayed choice. None passed. All linked outcomes agree for
repeated occurrences. 16 and 25 groups have no peer. Every group had
some displayed passing patch. From the frozen rankings, checking two
candidates instead of one would have found 208 and 187 passing groups
with peer versus 179 and 170 with own. This is a secondary observation
that assumes a reliable test and sufficient budget to run it. The archive
contains no comparable two-choice decisions by the judges.

For comparison with the paper, `Gap %` in the verifier expands each
group's gain over the five-run mean by its configuration's total number
of mixed groups divided by the number sampled. It divides the sum by
the full panel's gap between perfect selection and one random run.
For peer the estimates are 49.35% and 11.68%. This reweighting does
not reconstruct which peers would be available in a larger sample.
The table above uses the actual samples.

### Five attempts, with or without a split

| Panel | Pairs on 66 issues each | Mixtures | Own with five | Peer with 3 + 2 | Pooled with 3 + 2 | Size with five → split | Any success with five → split |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Python | 324 | 64,800 | 63.74% | 65.06% | 65.26% | 61.13 → 57.55% | 100 → 95.69% |
| Multilingual | 296 | 59,200 | 58.94% | 57.83% | 59.42% | 52.45 → 53.28% | 100 → 96.16% |

Issue bootstrap intervals for the peer change were [−3.31, +6.07]
and [−7.01, +4.62] points. The 124,000 mixtures reuse the same runs.
They are **not independent trials**. By construction five retries in
these groups always include a pass. The oracle column exposes this
selection effect. These results do not justify a default split.

### Costs

A shared archive pays for each of 1,200 runs per panel once. Acquiring
peers separately for every decision counts an issue's runs once per
represented configuration. Dollar figures below sum only reported
generation costs. Seconds sum recorded agent wall times.

| Panel and acquisition | Runs | Reported tokens | Known USD (runs measured) | Known serial seconds (runs measured) |
| --- | ---: | ---: | ---: | ---: |
| Python, shared | 1,200 | 2,727,038,304 | $1,068.24 (1,116) | 1,020,484 (1,116) |
| Python, separately | 4,440 | 9,789,748,821 | $4,134.90 (4,136) | 3,713,309 (4,126) |
| Multilingual, shared | 1,200 | 4,839,530,271 | $328.45 (75) | 1,205,434 (1,125) |
| Multilingual, separately | 4,160 | 16,524,510,062 | $1,085.13 (270) | 4,064,139 (3,865) |

The sums of ideal parallel runtimes for complete issues were 119,014
seconds for 65 of 82 and 151,386 for 76 of 91. The verifier also gives
sums over complete five-attempt batches and separately acquired pools.
There is no reliable end-to-end dollar or latency total. Judge latency,
some agent times, many agent costs and every GPT judgment cost are
absent. Sonnet judgments were $18.78 original and $19.02 reversed on
239 Python groups per presentation, $21.73 and $21.75 on all multilingual
groups. Opus was $70.82 for 239 and $74.33 for 240.

Selecting locally made zero model calls. In [one timed run](results/variance-timing.jsonl)
on a shared Apple silicon host with Python 3.14, loading the stripped
batch and choosing all first suggestions took 17.38 elapsed seconds
(0.87 CPU) and 28.51 elapsed seconds (1.25 CPU). Median issue selection
took 110 ms (6.3 ms CPU) and 215 ms (8.2 ms CPU). These times exclude
download, redaction, grading and writing reports. The high elapsed to CPU
ratio makes these measurements poor predictors for another host.

### Verify the results

```sh
python3 -B -m bench.variance.verify
python3 -B -m bench.variance.verify --json
python3 -B -m bench.variance.budget
# After obtaining the pinned inputs, rejoin labels and repeat the timing.
python3 -B -m bench.variance.grade work/variance bench/results
python3 -B -m bench.variance.timing work/variance
```

[Grading](variance/grade.py) requires the frozen content hashes and
cross-checks the candidate means against the published per-run outcomes.
[Verification](variance/verify.py) uses only the committed records.
The [allocation calculation](variance/budget.py) reconstructs support
for each subset without the original code. No SWE-rebench environment
or test was run here. These are archived outcomes under the original
evaluation, with no conclusion about general correctness.

## Attribution

Derived from [coding-agent-variance at e9a9223](https://github.com/miladshabanii/coding-agent-variance/tree/e9a92236c2b92fa7bd2ac3a723c666c14a5abdaf),
© 2026 Milad Shabani, and
[SWE-rebench leaderboard trajectories](https://huggingface.co/datasets/nebius/SWE-rebench-leaderboard-trajectories)
by Nebius under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Changes include hashing, removal of source and identifying fields, new
counts, selection rules and comparisons. These derived data in
`bench/results/variance-*` and `bench/results/overlap-*` retain
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). No endorsement
is implied. See [the upstream notices](https://github.com/miladshabanii/coding-agent-variance/blob/e9a92236c2b92fa7bd2ac3a723c666c14a5abdaf/LICENSE-CC-BY-4.0.md)
for third-party material.
