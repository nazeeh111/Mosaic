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
