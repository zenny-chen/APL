# Integer range contracts

[Attributes](attributes.md) · [Integer types](integer-types.md) · [Range loops](control-flow.md#range-loops) · [Pointer access](pointers.md) · [Runtime diagnostics](../compiler/diagnostics.md#asc-runtime-diagnostics)

**Design direction.** A range contract limits the values a program may supply, store or return. Authors can use an individual attribute or group clauses with `@contract`. Both declarations below impose the same obligation on their respective bindings.

```text
@range(0u32..=255u32)
var intensity: u32 = 128u32

@contract(range = 0u32..=255u32)
var brightness: u32 = 128u32
```

Both objects have type `u32`. The contract leaves signedness, value width, storage layout, arithmetic, overload identity and ABI unchanged. A call with `intensity` still passes a `u32`. A caller that needs a `u8` must perform an [explicit conversion](conversions.md#integer-conversion-policies).

## Bounds and subjects

Use `lo..<hi` for `lo <= value < hi` and `lo..=hi` for `lo <= value <= hi`. Require compatible, representable integer endpoints available at the [point of application](compile-time-evaluation.md#required-evaluation-sites). Both endpoints must be compile-time constants. A parameter such as `count` can still participate in a general precondition like `@requires(index < count)`. Ordinary [range loops](control-flow.md#range-loops) can use runtime endpoints.

| Subject | Obligation |
| --- | --- |
| `let` | Validate the initializer. |
| `var`, mutable field or mutable global | Validate initialization and preserve the invariant on each subsequent write. |
| Function parameter | Establish the precondition at the call boundary, including indirect calls. |
| Function result | Establish the postcondition for the value delivered on every normal return, including a trailing expression. |

An immutable field or global follows the initializer rule. [Global initialization](scope-and-visibility.md#global-initialization) must still complete at compile time. A copy into independent storage has its own declaration. A proof about the copied value can remain useful without imposing a permanent invariant on that new storage.

**Proposed parameter and result placement.** The example checks a value on entry and promises the same bound on return. The input precondition suffices to prove the result postcondition.

```text
fn keep_channel(@range(0u32..=255u32) x: u32) -> @range(0u32..=255u32) u32 {
    x
}
```

## Named ranges

```text
define VALID_ALPHA = 0u32..=255u32

@range(VALID_ALPHA)
var alpha: u32 = 128u32

if (VALID_ALPHA.contains(input)) {
    alpha = input
}
```

The equivalent grouped spelling is `@contract(range = VALID_ALPHA)`. The [range value](ranges.md#constant-ranges) is available at the use site. If `input` is the same immutable `u32` value at the test and assignment, the successful membership test proves the store is in range. ASC can eliminate a redundant guard. A second volatile read or a write that could change the checked value invalidates that reasoning.

A runtime range can drive a loop or membership test. It cannot supply a required constant bound to `@range`.

## Arithmetic and writes

Evaluate the right-hand side once using its declared [arithmetic policy](operators.md) and explicit conversions. If evaluation produces a value for the destination, check that value **before committing the write**. A failed check prevents this store. Earlier independent effects of evaluating the expression remain visible.

```text
@range(0u8..=200u8)
var x: u8 = 200u8
```

Each row starts with `x == 200u8`.

| Operation | Candidate value | Outcome |
| --- | ---: | --- |
| `x = add.wrap(x, 100u8)` | 44 | Commit 44 |
| `x = add.wrap(x, 1u8)` | 201 | Reject the store, leaving 200 |
| `x = add.saturate(x, 100u8)` | 255 | Reject the store, leaving 200 |
| `x.as_mut_ptr().store(201u8)` | 201 | Reject the same way as a direct store |

Wrapping occurs at the width of `u8`. Saturation uses its type maximum of 255. The range contract never clamps a value to 200. A checked operation that fails to produce a destination value cannot commit a store.

## Writes through aliases

```text
fn update(p: ptr<u8, read_write>, next: u8) -> unit {
    p.store(next)
}

fn sample(input: u8) -> u8 {
    @range(0u8..=200u8)
    var channel = 120u8
    update(channel.as_mut_ptr(), input)
    channel
}
```

For `sample(200u8)` the store succeeds. For an input of 201 the store must fail before modifying `channel`. The pointer parameter of `update` cannot erase the caller's invariant. The same function can store 201 through a pointer to an unconstrained `u8`.

- Preserve storage obligations through safe aliases, subviews, pointer offsets, casts, reborrows and calls. Apply the obligations of the actual destination even when several objects share a pointer type.
- A write through an overlapping byte view must preserve every complete affected value. For example, writing `1u8` to the most significant byte of a zero `u16` constrained to `0u16..=255u16` would produce 256. Reject that write even if the byte address is valid.
- Respect existing access rules. A write-only borrow grants no permission to read surrounding bytes. An atomic update cannot publish an invalid value and repair it afterward. Do not introduce extra volatile transactions. If ASC cannot prove or enforce the invariant under the available permissions and operation semantics, reject the safe write or view.

## Evidence and diagnostics

Normalize equivalent spellings into one obligation in ASIL. Retain the subject, integer type, both endpoint values, upper endpoint mode and check site. Store source locations separately so a spelling change alone need not invalidate a proof. Preserve this information or its proof through AIR. For `0u8..=255u8` the upper endpoint is 255 and inclusive. The full domain makes a membership check redundant for a valid `u8`. No `256u8` sentinel is needed.

Diagnose statically established violations at compile time. Keep necessary runtime guards for unresolved inputs. A check may be eliminated when a valid proof covers every relevant path and alias. A storage identity and associated contract data are one possible implementation. No particular pointer layout is required. [ASC Runtime Diagnostics](../compiler/diagnostics.md#asc-runtime-diagnostics) can add context even when the required safety policy is unchanged.

## Combining clauses

**Proposal for review.** Require simultaneous predicates to hold together. Deduplicate equivalent clauses in the semantic representation and keep all source locations. Diagnose a provably empty intersection, such as `0u8..<4u8` combined with `4u8..=8u8`. A later clause cannot override an earlier invariant. This proposal concerns distinct obligations. Duplicate assignments to a single setting still follow the [attribute rules](attributes.md#inheritance-and-precedence).

The following two sketches use a proposed `multiple_of` predicate.

```text
@range(8u32..=128u32)
@multiple_of(32u32)
var tile_width: u32 = 64u32

@contract(range = 8u32..=128u32, multiple_of = 32u32)
var other_width: u32 = 64u32
```

The allowed values under this proposal are 32, 64, 96 and 128. The predicate vocabulary and its spelling remain open.
