# Can two failed guards protect the right statement?

## Design before measuring the proposal

On [Requests 1142](sources.json), the archived public trace for the
unchanged source passes the payload and empty POST checks. Five of the
six distinct submissions still fail the HEAD example. One passes both
GET and HEAD and breaks empty POST. That version can pass the upstream
test alone. This is a **known development case** with complementary
results on four public checks. The base, input changes, upstream test
and earlier search results were visible during design.

Using the deferred command split from [the diagnostic study](CERTIFICATES.md),
a new zero-budget CLI run gave a witness missing HEAD. The [handoff](HANDOFF.md)
found one recorded program passing HEAD and failing empty POST. With
GET and payload unmeasured on that program, the possible minimum loss
was between one and three. Replaying its actual patch in full confirmed
exactly one loss. Diagnostics were separate from the new experiment.
The witness replay ran four tests in 71.89 seconds. Checking the
alternative used another 59.35 seconds. No agent ran.

### Proposal

When an early return in a submitted edit tests one category, look at
a second edit starting in the same place. It may cover another category
or use a larger set of categories. Try the union at that location.
If a literal default assignment is followed by conditional writes of
the same target, try protecting only that default. An early return
might otherwise hide the entire calculation for an exceptional category.
Use only selector syntax and constants from the submitted edits. Keep
source identities. Use the existing opt-in Python propagation mode.
Give the combination priority only for two distinct programs with
measured gains in opposite directions. Skipped checks cannot establish
either gain. Treat matching syntax and case conversion as heuristics.
Do not consult any reference implementation during proposal generation.

### Comparison

* Keep all six original inputs, the historical base, the exact four
  public checks, the upstream method and seed 378. Use a cap of 12
  additional distinct proposals, including reduction. Compare adaptive,
  paired, additive, greedy, whole unions, consensus, evolution and
  seeded random search with and without the new vocabulary. Seal the
  first outcome from each arm. Charge common measurements to each arm
  as if run separately, including failed searches and verification.
* Give two simpler competitors the same location. Try the broader
  guard around the entire function using the single-value donor's
  selector and the larger set. Also try the larger donor's own full
  selector and membership predicate on the default assignment alone.
  This second diagnostic can potentially match the effect with one
  source. Measure it even if the principal search succeeds.
* Test the base, every input, all distinct proposed answers and the
  historical fix on the original upstream check and a separate grid.
  Check method normalization, the presence and value of the length
  header, and preservation of the request body for uppercase and
  lowercase methods. Include GET, HEAD, POST, PUT, PATCH, OPTIONS and
  DELETE, with absent, empty and nonempty bodies. Include a user-supplied
  header and untouched metadata. Make no network requests. Compare the
  observations to the historical fix under the same environment. Repeat
  the proposed answers and the reference in fresh processes. Record
  disagreements. The original gate and the stronger criterion are
  different endpoints. A new repair has to differ from every input and
  pass both checks twice, and no input may pass both.
* Check a full Mosaic CLI workflow independently. Test each recorded
  donor withdrawal and distinguish the need for the two roles in this
  rule from necessity for all conceivable repairs. Run the existing
  20-pool [screen](PROPAGATION.md) for coverage of the new operation.
  Report abstentions. This is a retrospective test of applicability.
  Original agent inference prices and generation times are unavailable.
