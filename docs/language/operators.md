# Operators and arithmetic semantics

[APL overview](../../README.md) · [Type system](type-system.md) · [Lexical structure](lexical-structure.md) · [Compile-time evaluation](compile-time-evaluation.md)

**Design direction.** AL gives built-in operators fixed meanings and excludes user-defined operator overloading. Once the operand types are known, ASC can record the resolved operation without searching for a user-defined operator body. The examples cover scalar Booleans and fixed-width integers.

## Optional default and pointer operations

[`a ?? b`](optional.md#matching-and-defaults) evaluates the optional once and evaluates b only on absence. `?` in a type is a suffix. AL has no postfix `!` for unwrapping. [Pointer comparisons](pointers.md#provenance-and-comparisons) use compatible locations. Use `offset`, `distance_to` and `byte_distance_to` for pointer arithmetic.

[Array equality](arrays.md#equality) compares compatible shapes element by element with early exit. `!=` negates that result. There are no built-in array ordering operators.

## Logical and bitwise operators

Logical negation requires a [scalar Boolean](type-system.md#boolean-type). The working binary operator rules below keep integer masks distinct from Boolean conditions.

| Spelling | Inputs | Result | Meaning |
| --- | --- | --- | --- |
| `!b` | `bool` | `bool` | Logical negation |
| `a && b` | Two Booleans | `bool` | Logical conjunction |
| `a \|\| b` | Two Booleans | `bool` | Logical disjunction |
| `~x` | Integer of type `T` | `T` | Complement all bits within the value width |
| `x & y` | Two integers of type `T` | `T` | Bitwise AND |
| `x \| y` | Two integers of type `T` | `T` | Bitwise OR |
| `x ^ y` | Two integers of type `T` | `T` | Bitwise XOR |

```text
if (status & READY_MASK) { }            # Error. The result is an integer.
if ((status & READY_MASK) != 0) { }     # Valid. At least one selected bit is set.
if (bit.any(status, READY_MASK)) { }    # Same predicate with a named operation.
```

See [bit tests and reductions](bit-operations.md) for the distinction between inspecting selected bits and reducing a whole integer.

**Proposal.** Evaluate logical operands from left to right. Skip the right operand of `&&` when the left is false and of `||` when the left is true. The operators' Boolean types do not by themselves mandate short-circuit evaluation.

AL has no comma operator. Use a [block expression](expressions.md#block-expressions) to sequence actions and compute a result, or a tuple to retain multiple results.

## Operator mapping

| Source | Canonical operation | Status |
| --- | --- | --- |
| `a + b` | `add.wrap(a, b)` | Default integer addition |
| `a - b` | `sub.wrap(a, b)` | Proposed extension of the addition rule |
| `a * b` | `mul.wrap(a, b)` | Proposed extension of the addition rule |
| `a </ s` | `lshift.wrap(a, s)` | Working left-shift spelling |
| `a /> s` on an unsigned value | `lrshift.wrap(a, s)` | Proposed signedness rule |
| `a /> s` on a signed value | `arshift.wrap(a, s)` | Proposed signedness rule |

The shift spellings leave `>>` available as two adjacent closing angle brackets. Under [maximal munch](lexical-structure.md#maximal-munch), `>>=` becomes `>` followed by `>=`. Write `>> =` to close two generic lists before assignment. The named operations express logical and arithmetic shifts directly. No third right-shift token is needed under this proposal.

## Operator boundaries

The [continuation table](statement-termination.md#an-operand-is-required) lists the arithmetic, bitwise, logical, comparison, assignment, shift, optional and range spellings. A recognized prefix or binary operator still needs its operand after a newline. A compound assignment requires a right-hand side. Use the full token for this decision, including `</=` and `/>=`. The [scanner](lexical-structure.md#maximal-munch) never joins operators across whitespace or comments.

These rules fix spelling and statement boundaries. Operand constraints, evaluation of a compound assignment target and precise arithmetic policies remain separate operator design questions.

## Integer addition

Both operands must have the same [integer type](integer-types.md). [Explicit promotion](conversions.md) before the operation changes its width. A conversion of the result leaves the addition at the original width.

Let *N* be the value width of the operand type and *S* the mathematical sum before truncation. The range of the type determines overflow. A destination's [value contract](range-contracts.md#arithmetic-and-writes) applies to the computed value and leaves the operation's overflow policy intact.

| Operation | Rule | Example for 250u8 and 10u8 |
| --- | --- | --- |
| `add.wrap` | Keep the low *N* bits of *S* and interpret them in the operand type | `4u8` |
| `add.saturate` | Clamp *S* to the representable range | `255u8` |
| `add.checked` | Signal whether the exact sum is representable | Overflow |
| `add.overflowing` | Proposed pair of wrapped value and overflow flag | `(4u8, true)` |

For signed eight-bit inputs 127 and 1, wrapping produces −128 and saturation produces 127. The result interface for `add.checked` is open. A candidate is `Result<T, Overflow>`. Under that candidate an overflow value can itself be a valid compile-time result. Failing to evaluate an expression is a different condition.

## Shift counts

**Working proposal.** Let `N = bitwidth(T)` for the type `T` of `a`, with `N > 0`. Use the [logical width](integer-types.md#width-storage-and-alignment), excluding padding. The examples accept an unsigned count `s`. Use its entire value before applying either policy. In particular, do not truncate the count to a target shift-count register first.

- **Wrap** uses `k = s % N`. This wraps the count. Bits shifted out of the value are discarded.
- **Clamp** uses `k = min(s, N)`. The endpoint `k = N` is defined explicitly below.

| Operation family | For 0 ≤ k < N | At k = N |
| --- | --- | --- |
| `lshift` | Shift left and fill low bits with zero | Zero |
| `lrshift` | Shift right and fill high bits with zero | Zero |
| `arshift` | Shift right and replicate the original most significant bit | All zeros or all ones according to that bit |

Each family accepts `.wrap` or `.clamp`. At zero the input is unchanged. At the clamp endpoint, a backend may synthesize the answer directly. A backend shift instruction that rejects a count of *N* cannot implement the endpoint unaided.

### Boundary vectors

Input `a = 0x80000001u32`. Each output below is a 32-bit hexadecimal bit pattern.

| Count | Left wrap | Left clamp | Logical right wrap | Logical right clamp |
| ---: | --- | --- | --- | --- |
| 0 | `80000001` | `80000001` | `80000001` | `80000001` |
| 1 | `00000002` | `00000002` | `40000000` | `40000000` |
| 31 | `80000000` | `80000000` | `00000001` | `00000001` |
| 32 | `80000001` | `00000000` | `80000001` | `00000000` |
| 33 | `00000002` | `00000000` | `40000000` | `00000000` |
| 64 | `80000001` | `00000000` | `80000001` | `00000000` |
| 256 | `80000001` | `00000000` | `80000001` | `00000000` |

A second set exercises sign fill. Interpret `0xFE` as the signed value −2 in eight bits.

| Count | Arithmetic right wrap | Arithmetic right clamp |
| ---: | ---: | ---: |
| 0 | −2 | −2 |
| 1 | −1 | −1 |
| 7 | −1 | −1 |
| 8 | −2 | −1 |
| 9 | −1 | −1 |
| 256 | −2 | −1 |

### A practical edge case

The common low-bit mask formula needs care at full width. For a 32-bit all-ones mask, wrapping the count in `(1u32 </ 32u32) - 1u32` yields zero under the proposed subtraction rule. The following expression also works at the endpoint.

```text
define WIDTH = 32u32
define MASK = sub.wrap(lshift.clamp(1u32, WIDTH), 1u32)
# MASK = 0xFFFFFFFFu32
```

For widths greater than 32 this expression still yields all ones. A caller that needs a diagnostic for an excessive width must check the width separately.

## Lowering obligations

An AIR operation should retain value width, fill policy, and count policy until a pass has implemented them. For a 32-bit left shift, one possible lowering uses the following pseudocode.

```text
safe_count = s % 32
candidate  = shift_left_32(a, safe_count)
wrapped    = candidate
clamped    = select(s >= 32, 0u32, candidate)
```

This keeps the shift count in range even if both inputs to `select` are evaluated. A mask of `N - 1` can replace the remainder only for power-of-two widths. For example, at width 24 a count of 24 wraps to zero, while `24 & 23` gives 16.

## Open questions

Should short-circuit evaluation be required for both binary logical operators? The examples do not rely on a particular choice.

The full precedence table, associativity, compound assignment semantics, signed shift counts, division by zero and signed division overflow remain open. Explicit parentheses in these examples avoid depending on a future precedence decision.
