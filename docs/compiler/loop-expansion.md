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

## Range lowering

[Range loops](../language/control-flow.md#range-loops) specify the values observed by the body. Keep the element type, endpoint mode and iteration count distinct in AIR. A full `u8` traversal has 256 visits. Encoding that count in eight bits would make it indistinguishable from an empty traversal. A trip count need not be materialized at all.

### One implementation for an unsigned cursor

Evaluate the inputs once and reject zero step before testing for an empty traversal. With a positive step, the following tests keep the unsigned cursor within its type, including when `hi` is the largest representable value. Run the stop test after iteration cleanup on both ordinary fallthrough and `continue`.

| Range | Enter when | Stop before adding when |
| --- | --- | --- |
| `lo..=hi` | `lo <= hi` | `hi - i < step` |
| `lo..<hi` | `lo < hi` | `hi - i <= step` |

At the test, `i <= hi` so the subtraction is safe. If the test permits advancement, the next value is at most `hi` for a closed range and strictly below it for a half-open range. Neither form needs to compute `hi + 1`. For signed types, the gap can exceed the positive limit of the element type. Use a proven distance calculation or a wider representation.

With `lo = 0`, `hi = 250` and `step = 10`, equality in the gap test matters. The closed traversal reaches 250 and the half-open one stops at 240. With `hi = 254`, both stop at 250 after 26 visits. A test that only checks `i == hi` could miss the endpoint and wrap. The [C++17 experiment](../../experiments/README.md#unsigned-range-iteration) compares this algorithm against a wider reference for every byte-sized input.

### Control-flow traces

```text
fn visit() -> unit {
    for i in 0u8..=255u8 {
        defer { leave(i) }
        if (i == 254u8) { continue }
        if (i == 255u8) { break }
        process(i)
    }
    done()
}
```

Assume the three calls record events. The trace starts with `process(0), leave(0)` and continues in pairs through `process(253), leave(253)`. The suffix is `leave(254), leave(255), done()`. The body is entered 256 times, `process` runs 254 times and cleanup runs 256 times. Replacing the final `break` with `continue` must produce the same trace. Moving the break to 17 yields 18 body entries, 17 calls to `process` and 18 cleanups. No entry for 18 is permitted.

A lowered loop must register a `defer` only when execution reaches it. Run registered actions in reverse registration order in each exited scope, innermost first. Keep return values safe across cleanup. A vectorized implementation must suppress effects and invalid accesses in inactive lanes, including lanes beyond a data-dependent exit. Use a different implementation if the target cannot preserve these properties.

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
