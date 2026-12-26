# Floating-point arithmetic contracts

[Formats and casts](floating-point.md) · [Attributes](attributes.md) · [ASC and AIR](../compiler/semantic-analysis.md)

**Design direction.** Use [IEEE 754-2019](https://standards.ieee.org/ieee/754/6210/) as the reference for standard binary operations. AL makes additional choices about expression evaluation, contraction and NaN results. A schedule or optimization cannot weaken a required guarantee. An implementation must preserve the contract through lowering, use a conforming fallback or diagnose the unsupported requirement.

## Strict defaults

| Field | Default | Effect |
| --- | --- | --- |
| `round` | `nearest_even` | RNE for ordinary arithmetic, float-to-float and integer-to-float rounding |
| `float_to_integer_round` | `toward_zero` | RTZ for floating to integer conversion |
| `input_subnormal` | `preserve` | Retain subnormal inputs |
| `output_subnormal` | `preserve` | Gradual underflow where the format supports it |
| `contract_fma` | `off` | Preserve separate multiply and add operations |
| `nan` | `canonical` | Ordinary arithmetic producing a NaN returns the format's canonical quiet NaN |
| `signed_zero` | `preserve` | Keep the distinction between positive and negative zero |
| `exceptions` | `nontrapping` | Continue with the defined result, without an implicit language throw |
| `fast_math`, `reassociate`, `reciprocal_approx` | `false` | No implicit regrouping or approximate reciprocal replacement |
| `assume_finite`, `ignore_signed_zero` | `false` | No assumption of finite inputs or interchangeable zeros |

One explicit operation takes priority over an ambient default. The [lexical context](attributes.md#inheritance-and-precedence) supplies other settings. Diagnose conflicts with mandatory function guarantees. Even an optimized build retains the strict defaults unless the source or selected configuration grants a specific permission.

## Rounding

The short names apply to operations such as `add.rne(x, y)` and [casts](floating-point.md#conversion-rules). The long names apply to attribute fields. The table rounds the exact inputs to integers.

| Attribute | Suffix | Rule | 1.5 | 2.5 | −1.5 | −2.5 |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| `nearest_even` | `rne` | Nearest, ties to even | 2 | 2 | −2 | −2 |
| `toward_zero` | `rtz` | Truncate toward zero | 1 | 2 | −1 | −2 |
| `toward_positive` | `rup` | Toward positive infinity | 2 | 3 | −1 | −2 |
| `toward_negative` | `rdn` | Toward negative infinity | 1 | 2 | −2 | −3 |
| `nearest_away` | `rna` | Nearest, ties away from zero | 2 | 3 | −2 | −3 |

ASC records the requested mode on the operation. Host defaults and compilation order cannot select it. Stochastic rounding is deferred to AI compute design, including seeds, stream ownership and reproducibility under parallel scheduling.

## Subnormals and signed zero

Input and output policies are independent. `input_subnormal = flush_zero` replaces a subnormal operand with zero before the operation. `output_subnormal = flush_zero` flushes a subnormal floating result. Preserve the sign when signed zero is required. Specify flag behavior for relaxed flushing before standardizing that mode.

For `x = bitcast<f32>(0x00000001u32)`, the default `i32(x)` is zero. With preserved input, `cast.rup<i32>(x)` is 1 and `cast.rdn<i32>(-x)` is −1. Flushing the inputs makes both zero. Integer output has no subnormal representation.

Positive and negative zero compare equal. With default nontrapping handling, dividing positive one by them produces opposite infinities. Under RNE, replacing `x + 0.0f32` by `x` can change the sign when `x` is negative zero.

## Fused multiply-add

| Operation or policy | Required behavior |
| --- | --- |
| `a * b + c` under `off` | Round the product, then round the sum |
| `a * b + c` under `allow` | Permit contraction of an eligible expression, subject to all other guarantees |
| `mul_add(a, b, c)` | Explicit separate operations even under `allow` |
| `fma(a, b, c)` | Compute the exact product plus addend and round once, even under `off` |

A hardware FMA is an implementation choice for the last row. A separate multiply and add cannot generally implement that row. A possible `require` policy for eligible expressions still needs an exact matching rule.

```text
define A = 4097.0f32
define B = 4097.0f32
define C = -16785408.0f32
define SPLIT = A * B + C
define FUSED = fma(A, B, C)
```

Under strict defaults, the exact product 16785409 is halfway between 16785408 and 16785410. RNE selects 16785408. Starting with clear flags, the two expressions have distinct observable results.

| Expression | Result | `f32` bits | Inexact condition |
| --- | ---: | --- | --- |
| `SPLIT` | 0 | `0x00000000` | Yes |
| `FUSED` | 1 | `0x3F800000` | No |

Use this pair to check constant evaluation, direct calls, inlining and optimized builds. An implementation must also account for observable flags or throws when deciding whether contraction is legal.

## NaN handling

For ordinary arithmetic results in the following formats use these canonical quiet NaNs.

| Format | Canonical bits |
| --- | --- |
| `f16` | `0x7E00` |
| `bf16` | `0x7FC0` |
| `f32` | `0x7FC00000` |
| `f64` | `0x7FF8000000000000` |

**Canonical** changes the arithmetic NaN result. Copies, raw transfers and valid [bitcasts](conversions.md#scalar-bitcast) preserve the original sign, signaling bit and payload. A signaling input to ordinary addition still raises the invalid condition even when canonicalization discards its payload.

**Propagate** uses source operand order for same-format arithmetic with a NaN result. Select the first signaling NaN, otherwise the first quiet NaN. Quiet the selected value, retaining its sign and remaining payload. If the operation created a NaN without a NaN operand, use the canonical value. An optimizer may not commute operands when that would change the selected payload. Cross-format payload mapping and operation-specific special cases need separate rules.

```text
let q = bitcast<f32>(0x7FC00001u32)
let s = bitcast<f32>(0x7FA00002u32)
let raw = bitcast<u32>(s)                  # 0x7FA00002
let normal = bitcast<u32>(q + s)           # 0x7FC00000
let propagated = @arithmetic(nan = propagate) {
    bitcast<u32>(q + s)                    # 0x7FE00002
}
```

Explicit construction of quiet and signaling NaNs is supported in the design. Candidate spellings include `float.qnan<f32>()` and `float.snan<f32>(payload = 2u32)`. Reject payloads that cannot encode the requested category. Classification candidates include `float.is_nan`, `float.is_qnan`, `float.is_snan`, `float.is_normal`, `float.is_subnormal`, `float.is_finite`, `float.is_infinite`, `float.signbit` and `float.is_negative_zero`. A target-native payload policy would require an explicit loss of portability.

## Conditions, flags and control flow

Track five conditions separately from how the program observes them.

| Condition | Example |
| --- | --- |
| Invalid | Zero divided by zero, or a signaling NaN used in addition |
| Divide by zero | Nonzero finite value divided by zero |
| Overflow | Rounded exponent exceeds the destination range |
| Underflow | A tiny, inexact result under ordinary gradual underflow handling |
| Inexact | The rounded result differs from the exact value |

- `nontrapping` continues with the defined result. The condition can still occur.
- `record` makes status flags available. Flag lifetime, clearing and aggregation need an execution-model specification.
- `throw` requests a catchable language exception for selected conditions. A device must have a defined lowering or report that the request is unsupported.

For [SPMD](spmd.md), a proposed explicit result keeps status local to each invocation.

```text
let (value, flags) = div.with_flags(a, b)
let invalid_lanes = subgroup.ballot(flags.invalid)
```

The vote must satisfy subgroup participation rules. Do not silently unwind a lane past a required barrier. Exception types, handlers, resumption, precise trap behavior and device support remain separate work. [Static assertions](compile-time-evaluation.md#static-assertions) are checked at compile time. Runtime assertions and `dbg_brk()` remain separate debugging work.

## Mixed precision and reproducibility

Before ordinary mixed-format arithmetic, promote inputs explicitly to a common type. Candidate intrinsics include `mul.widen<f32>`, `fma.widen<f32>`, `dot.accumulate<f32>` and `matmul.accumulate<f32>`. A schedule records input storage, multiplication semantics, accumulation format and order, and final output conversion.

| Inputs | Candidate computation | Accumulator | Constraint to verify |
| --- | --- | --- | --- |
| `f16` | Exact finite product in `f32` | `f32` | Preserve subnormals and the stated reduction order |
| `bf16` | Product with explicit rounding or fusion | `f32` | Check exponent range as well as precision |
| `f32` | `tf32` mode by permission | `f32` | Input precision loss requires authorization |
| Explicit FP8 pair | Target-specific widened product | `f16` or `f32` | Specify input formats, scales and rounding points |

Two finite binary16 inputs need at most 22 significant product bits. Their smallest positive product is `2^-48` and their largest magnitude is below `2^32`. Binary32 can represent each product exactly. For bfloat16, even `2^-126 * 2^-126` is below the smallest positive binary32 subnormal. A shared accumulator type alone cannot justify a rewrite.

1. **Operation accuracy.** For correctly rounded basic operations, compute as if exact and round to the destination. For RNE without overflow, the error is at most half the spacing between adjacent values bracketing the exact result. Specify transcendental accuracy separately.
2. **Expression reproducibility.** Fix operation order, intermediate formats, fusion and exceptional behavior. The FMA example shows why individually correct operations can disagree.
3. **Algorithm reproducibility.** Also constrain reductions, tiling and parallel combination order where observable. A per-operation bound cannot guarantee a half-ULP bound for a complete algorithm.

Apply the same requirements to [floating arithmetic RMWs](atomic-operations.md#floating-point-atomics). Check retries for observable effects and native instructions for space-dependent subnormal handling. A reproducible reduction needs an algorithmic guarantee beyond atomic ordering.

## Performance profiles under review

`strict` is the baseline. A performance profile may allow contraction. A more permissive profile may separately authorize reassociation, approximate reciprocals, flushing, native NaN behavior or ignoring zero signs. None of those permissions follows from another. The exact `balanced` and `fast` bundles, flag names and math library bounds remain proposals. See [compiler configuration](../compiler/semantic-analysis.md#configuration-and-reuse).
