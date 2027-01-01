# Do intermediate edits help when a local model chooses what to try?

## Protocol before the first repair prompt

Use the same ten CPython functions as the [aggregate study](RECORDS.md),
including the functions with few failures. Use four further seeds
416101 to 416104 for each one. Keep all 40 draws. Record repeated
faulty programs. The functions, examples and mutation grammar are
familiar development data. The seed of a draw can change the workers'
inputs even when its starting source is the same.

Each worker is a small loop that takes **three model decisions**, even
if its local panel passes. There are four workers per draw. All use the
same weights and deterministic decoding. Their differences come from
separate samples of twelve public examples and different orderings
of the available edits. None sees another's work. These are correlated
attempts by a constrained editor. They cannot estimate the behavior of
an unrestricted software engineering agent.

* Each step shows the function name, one local failure if any, and up
  to four possible one-line edits. The options come from independently
  harmful lexical mutations of the original function. An option can
  remove an injected fault or introduce another. The worker sees the
  current and proposed lines but has no direct access to the reference
  source or a list of injected faults.
* Score the letters A through D with a [local CPU implementation](choice/local.py)
  of one forward pass of the installed Qwen3 0.6B GGUF. Choose the
  highest logit among the offered positions. Never execute generated
  text. Apply one allowed substitution. Keep it only on a strict gain
  in local pass count. Preserve every proposed program, including
  immediate reversions, and the final accepted version.
* The driver hashes prompt bytes and token IDs. Record all four logits,
  the actual action, the test masks before and after it, program hashes,
  input tokens, inference batches and CPU and elapsed seconds. Separate
  workers in a batch have separate causal attention. Freeze these records
  and exit the inference process before doing any recovery. A replay
  must check the identical input and local outcomes before it can resume.

## Controls and grading

A calibration on four permutations of a capital-city question produced
A, B, A, A. Four direct requests to emit a letter produced the same
sequence. Six capital completions with the answer names as choices
all succeeded. A standalone and batched evaluation of the first one
agreed within 0.002 logit units. These checks exposed a positional bias.
They cannot validate all numerical details of the scorer.

Include a **first-option** control using the same menu procedure and
always choosing the first available edit. We measured prompt sizes
on those actions before the model run. Also include a model-free control
that tries every offered edit and chooses the strongest local gain.
Charge all of its extra evaluations and include its discarded edits in
its own history. Record outcomes for each control on all 40 tasks.

On the model histories, compare complete input selection,
final versions alone with recovery, recovery using the one equality,
the same budget with its verdict alone, splitting into 48 checks,
handwritten per-example distances, greedy changes, whole unions and
crossover with mutation. All searches get the same eight additional
trials. The two alternative generators also receive the equality-based
search. Do not count a passing original as a recovery.

Seal public nominations first. Reconstruct each program from whole-line
choices independently of the planner, then execute all public checks and
replay nominations and failed witnesses. Test public passes on 64 further
inputs per function. Report repeated faulty sources, solutions already
in a worker's history, distinct new solutions, rejections, misses,
cases requiring multiple histories, model-only costs, total computation
and simple alternatives. Count a result as new only within its named
pool. Keep populations with passing workers visible.

This is an experiment in using already-paid-for attempts. The comparison
does not assume a model is a more effective way to produce candidate
edits than cheap local search. An easy, guided vocabulary and cheap
in-process examples favor a direct enumerator.

## Optional local generation

The [generator](choice/generate.py) and [CPU scorer](choice/score.c)
are benchmark-only. The Mosaic package has no runtime dependency on
them. Only the exact weights with SHA-256
`7f4030143c1c477224c5434f8272c662a8b042079a0a584f0a27a1684fe2e1fa`
are accepted. Use your own trusted copy. No checkpoint is distributed
or downloaded. The backend implements the GGUF Q4_K and Q6_K formats
documented in [llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/gguf-py/gguf/quants.py)
and the [Qwen3 decoder](https://github.com/huggingface/transformers/blob/main/src/transformers/models/qwen3/modeling_qwen3.py).
Its tokenizer handles the ASCII prompts in this study. It scores only
the four requested single-token logits. This is a custom implementation.
Exact agreement with other runtimes has not been established.

For CPython 3.14.7 on Apple silicon, start with a fresh project-local
directory. Build the native helper from the reviewed source. Never pass
a prebuilt untrusted shared library. Use the same compiled bytes to
continue an interrupted collection.

```sh
mkdir -p work/local
clang -std=c17 -Wall -Wextra -Werror -O3 -ffp-contract=off -dynamiclib \
  bench/choice/score.c -framework Accelerate -o work/local/score.dylib
python3 -B -m bench.choice.generate work/local/inputs \
  --library work/local/score.dylib --gguf "$LOCAL_QWEN_FILE"
```

## Collection before search

All 480 decisions on all 40 draws chose **the first option**. The
[recorded logits](results/choices.json.gz) therefore describe the same
actions as the first-option control. This finding is sufficient to rule
out attributing any gain over final versions to intelligent choices by
the model. We retain the entire population and all planned comparisons.
The strong bias could reflect the small model, prompt or implementation.
We cannot separate these explanations from these data.

The generation process exited after 8,132.65 seconds on a shared Apple
silicon host. Its user plus system CPU time was 364.47 seconds. Scoring
85,143 input tokens in 165 batches accounted for 8,067.25 seconds of
elapsed time and 361.19 CPU seconds. No API was used. The price of the
hardware and energy is unknown.

The generation protocol and search source are fixed at
`d16159f9aa718cc6babb46dccabc66ec8acc0201`. Canonical JSON SHA-256 of
the input is `213c880efc5fb07ebb84b5590c10c9b7e1151e546b062c478591b2758e164f98`.
