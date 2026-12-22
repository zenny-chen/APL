# Loop expansion and compiler budgets

[Control flow](../language/control-flow.md#loop-forms) · [Required evaluation](../language/compile-time-evaluation.md) · [Semantic analysis](semantic-analysis.md) · [Diagnostics](diagnostics.md)

**Design direction.** `@comptime for` computes in the evaluator. `@unroll` controls the implementation of a loop whose body may use runtime data. A request to unroll never permits an extra read, write, barrier or cleanup.

## Unroll forms

| Annotation | Request | If ASC cannot satisfy it |
| --- | --- | --- |
| `@unroll` | Choose a profitable factor or expand fully | Keep the loop |
| `@unroll(factor = 4)` | Prefer groups of four | Use a legal alternative |
| `@unroll(force = true)` | Fully expand the annotated loop | Diagnose the unmet requirement |
| `@unroll(factor = 4, force = true)` | Require groups of four for the main loop | Diagnose the unmet requirement. A short tail is allowed. |

Validate the loop target, constant positive integer factor and Boolean force flag before optimization. An invalid attribute is always a diagnostic. A valid hint can be declined for register pressure, instruction footprint, occupancy or an unknown trip count. A forced requirement applies even at `-O0`. Report the reason if ordered effects, control flow, insufficient static information or a resource limit prevent it.

## Constant indices

```text
@unroll(force = true)
for i in 0usz..<4usz {
    define WIDTH = 8usz * (i + 1usz)
    process<WIDTH>(input, output)
}
```

Here the complete iteration sequence is statically known. Each copy gets its own lexical scope and immutable constant index, with no address or required runtime cell. Before checking expressions that depend on `i`, ASC binds the corresponding index and resolves the dependent generic arguments. The four calls specialize `process` for 8, 16, 24 and 32 in that order. The buffers can be runtime objects. The same binding can supply a static length, attribute argument or `@comptime if` test. The latter still requires compile-time work in the selected path.

Only **forced complete expansion with a statically determined iteration sequence** grants this index guarantee. A hint that happens to succeed at `-O3` cannot legalize `process<i>()`. A forced factor alone leaves a potentially dynamic base. Reject a required static index when the guarantee is absent. Never change this decision based on optimizer success or silently substitute a partial loop for a required full expansion.

## Partial expansion

```text
@unroll(factor = 4)
for i in 0usz..<count {
    output[i] = input[i] * scale
}
```

For a runtime `count`, let `groups = count / 4` and `tail = count % 4`. For each group `g`, perform the original body for indices `4*g + k` with `k` from 0 through 3. Only `k` is a fixed offset. Visit the last `tail` indices with scalar cleanup or a mask that suppresses every out-of-range effect. Use overflow-safe range calculations.

| Count | Full groups | Tail indices |
| ---: | ---: | --- |
| 0 | 0 | None |
| 3 | 0 | 0, 1, 2 |
| 4 | 1 | None |
| 10 | 2 | 8, 9 |
| 268435456 | 67108864 | None |

Preserve source order wherever observable, including loop-carried dependencies, [atomic and volatile accesses](../language/access-modes.md), arithmetic contracts, [barrier participation](../language/synchronization.md) and [cleanup](../language/defer.md#cleanup-order). For example, a `continue` in the first copy of an ordinary range loop advances to the second copy of the same group. A `break` in the first copy skips the rest of the group and any tail. Resolve labeled exits against the original constructs. A masked copy must not register cleanup or access an inactive element.

## Resource limits

**Design direction.** ASC provides configurable limits for required evaluation, expansion and specialization. **Proposed CLI spellings** follow. Defaults and exact accounting units remain implementation decisions.

| Option | What to track |
| --- | --- |
| `--comptime-max-steps` | Evaluator work, including calls and cleanup |
| `--comptime-max-depth` | Active evaluator call depth |
| `--comptime-max-memory` | Evaluator memory use |
| `--comptime-max-iterations` | Iterations in an evaluated loop |
| `--max-unroll-count` | Copies requested for one loop |
| `--max-expanded-nodes` | Total generated AST or AIR nodes across nested expansions |
| `--max-instantiation-depth` | Active generic instantiation depth |
| `--max-instantiations` | Cumulative generic instantiations |

Estimate nested costs before materializing copies, then track actual consumption. Use checked or saturating cost arithmetic. Three fully expanded loops with 1,024 visits each can request 1,073,741,824 distinct `process<i, j, k>` specializations. A per-loop limit alone cannot bound this. Budget exhaustion is distinct from proving that evaluation never terminates.

If the user only requested a hint, reduce the factor or leave a legal loop. If required evaluation, mandatory specialization or forced expansion exceeds its limit, stop and report the request, source chain, limit and observed or estimated cost. Do not generate a runtime fallback for required evaluation. Never weaken a [verification obligation](memory-verification.md#verification-budgets) to fit a budget.

For example, with a hypothetical limit of 65,536 copies, `@unroll(force = true)` on the 268,435,456-element example must fail. The factor-four form can still use the grouped loop when its body permits dynamic indices. A report for the IDE or an agent can show the requested form, chosen factor, tail strategy, specialization count and any reason for refusal.
