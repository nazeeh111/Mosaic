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
