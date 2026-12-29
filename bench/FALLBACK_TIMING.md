# How much does starting Django for each edit cost?

## Protocol before measurement

Measure public feedback on a [known repair](FALLBACK.md). Keep the exact
programs, public checks and decision rule fixed. Earlier observations are
known. This tests the cost and accuracy of replay on reviewed edits, with
no claim about independent certification, unseen issues or the frequency
of recovery.

Use the [public record](results/fallback-public.json.gz) from
`6c65ca397762f259ce053c40e0f05716bec5b987`. Its SHA-256 is
`f00dc6054f8f18c9b5e23ffa79c6483f19e187af8942b789154f8926b4841fc1`.
Take the first occurrence of each tree across adaptive, single and agreement
in that order. The 24 hashes in order have Mosaic digest
`1380254dee68cbbd410ea49661256e1c2e39cac35af7983b847f5f000496de5d`.
They cover the base, ten distinct failed inputs from 21 submissions,
twelve unsuccessful adaptive proposals and one winner proposed by both
single-input deletion and agreement. Three proposals failed to compile.
The shared winner gives agreement no advantage over deletion.

1. **Fresh** uses the existing [probe](fallback_trial.py). Stage Django
   once per run, replace both files for each program and use one isolated
   Python process for all seven checks on each valid tree.
2. **Bytecode** uses the same probe and process boundaries. During the first
   valid observation, cache the imported, unedited Django modules in the
   disposable checkout. Charge cache construction. Neither editable file
   may have cached bytecode.
3. **Methods** starts Django once and tests the real forms in that process.
   Accept only the reviewed hashes. Require the same syntax outside the two
   `id_for_label` bodies, including unchanged signatures and decorators.
   Install the reviewed implementations for one observation and restore
   the original descriptors even after an exception. Count valid programs
   outside that restriction as misses and run them with Fresh. Stop on
   unreviewed input or setup failure.

Run Fresh, Bytecode and Methods in order, then Methods, Bytecode and Fresh in
reverse order of trees. Each of these six runs starts from an independent
checkout without a prior result cache. The OS file cache may be warm.
For every run require the exact seven public verdicts, ordered exception
names and syntax rejections from the earlier observations. Recompute the
three decisions with the new outcomes in their original policy order.
Check proposal sequences and choices. Apply the winning patch and run
two additional, unmodified Fresh probes in each run. Preserve costs,
misses and disagreement even when a comparison fails.

Report wall and CPU seconds including children, checkout, program testing,
decision replay, confirmations and cleanup. Report shared archive and
trace reconstruction separately, also including it once per strategy in
a standalone total. Compare the sum over both orders against the faster
accurate fresh-process alternative for each metric. Record launches and
results for both orders separately. This is a small paired measurement
under variable machine load. It cannot establish statistical significance.
Recovery makes zero model calls. The original agent costs are unknown.
