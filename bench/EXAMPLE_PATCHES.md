# How much missing behavior fits in a patch budget?

This study measures **context**. A useful example is a previously measured
program that passes at least one check the current witness failed. Separate
examples can be incompatible. Neither a combined fix nor a better outcome for
the next agent follows from this score.

## Protocol fixed before sizing any patch

[Input identities and budgets](results/example-patches-inputs.json) pin
canonical report digests and SHA-256 file digests. Keep three panels separate.

* **Archive** takes the final 3,072-state Jekyll reader search and plain SymPy
  search. Earlier budgets of the same search do not count as separate trials.
* **Field** takes all five unresolved [field](DISTANCE.md) branches from three
  packages. These are controlled edits in real repositories.
* **Controlled** takes every unresolved decision in the 216 draws × 10
  policies of the [experience](EXPERIENCE.md) study. Use the recorded public
  traces and deterministic reconstruction of the Python functions. Draws and
  policies share inputs. These observations are correlated.

Keep misses with zero useful examples. Use the recorded witness or the same
nearest-program rule on public traces. Count distinct missing checks passed
by at least one selected valid, fully measured tree. Charge the UTF-8 bytes
of each Git patch from **that witness**, independently. Budgets per miss are
256, 1,024, 4,096 bytes and uncapped. Exclude metadata from the patch budget.

1. Take the current `examples.by_tree` in planner order, skipping patches
   too large for the remaining budget. This simulates attaching patches to
   the existing list of IDs.
2. Greedily choose the most new checks that fit, breaking ties by fewer
   bytes, fewer lost preserved checks and then smaller tree ID.
3. Greedily choose the most new checks per byte, then use the ties in step 2,
   including its preference for more new checks.
4. Optimize the covered union, then minimize total bytes, summed losses of
   preserved checks, number of examples and the tuple of sorted tree IDs.

Compare the production selection to an independent exact oracle. Report
coverage against all missing checks and the subset demonstrated by any
eligible tree, plus bytes and costs. Validate patches using Git and compare
the resulting files with their target trees. Exercise the live CLI on copies
of the archived and field reports with examples, at the uncapped equivalent.
The controlled panel uses recorded public outcomes, without new check runs.
Store digests, sizes and masks, never patch contents.
