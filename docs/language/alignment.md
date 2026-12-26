# Storage layout and alignment

[Arrays](arrays.md#shape-and-indexing) · [Integer widths](integer-types.md#width-storage-and-alignment) · [Attributes](attributes.md#applicability-and-diagnostics) · [Lowering examples](../reference_manual/array-values.md#prove-the-entire-footprint)

## Fixed array layout

For an eligible element type T, let `S = bytewidth(T)` and `A = alignof(T)` in bytes on the selected target. S includes internal and trailing padding and is a positive multiple of A. The default fixed-array layout is contiguous.

| Property of `Array<T, N>` | Rule |
| --- | --- |
| Natural alignment | A |
| Element stride | S |
| Offset of valid slot i | `i * S` |
| Object size for positive N | `N * S` |
| Object size for zero N | A |
| Accessible span of the element view | `N * S`, even when N is zero |

Apply these formulas recursively. The last axis varies fastest. For `Array<T, M, N>` the row stride is `bytewidth(Array<T, N>)`. Use checked layout arithmetic. Reject an unrepresentable type layout even if the optimizer could eliminate a particular object. Preserve [observable padding](ownership.md#observable-padding). Alternative explicit layout policies remain open. [Dispatch order](../compiler/dispatch-order.md) alone cannot change the layout.

Assume `bytewidth(i32) == 4usz` and `alignof(i32) == 4usz`.

| Type | Outer elements | Integer elements | Bytes of integer payload | Object bytes |
| --- | ---: | ---: | ---: | ---: |
| `Array<i32, 4>` | 4 | 4 | 16 | 16 |
| `Array<i32, 0>` | 0 | 0 | 0 | 4 |
| `Array<i32, 16, 0>` | 16 | 0 | 0 | 64 |
| `Array<i32, 0, 16>` | 0 | 0 | 0 | 4 |

An empty array occupies one alignment unit so adjacent addressable row objects can have distinct positions and positive stride. Its `as_ptr()` authorizes **zero** element bytes. A pointer to a row object and a pointer into that row therefore have different bounds. Elide unused storage only if identity, lifetime and observable behavior are preserved.

## Object alignment

`@align(N)` on an addressable `let` or `var` declaration requests a minimum byte alignment for that object. The same rule covers scalars and aggregates. N must be a positive power of two, representable as a compile-time `usize`, at least the natural alignment and supported for the target placement. A bare integer in this position has `usize` context. Reject invalid, weakening, conflicting or unsupported requests. Never silently round down. A target support query such as `target.supports_alignment(64usz)` can guard a declaration with [conditional compilation](compile-time-evaluation.md#selection-rules). Check the concrete storage class and address space as well.

```text
@align(16) var counter = 0u32
@align(64) let table = Array<u32, 8>.repeat(0u32)
let other = table
static_assert(alignof(table) >= 64usz)
static_assert(alignof(other) == alignof(Array<u32, 8>))
```

Assume a target that supports the requests. `@align(0)` and `@align(3)` fail the positive power-of-two rule. `@align(2)` on a four-byte-aligned `u32` would weaken the guarantee and is also an error. Stronger placement leaves type identity, overload selection, the object's `bytewidth` and element stride unchanged. Copying or moving the value into another declaration leaves the destination's own placement rules in effect. An address preserving borrow must satisfy the applicable alignment contract. See also the separate [atomic requirements](../compiler/atomic-lowering.md).

## Static alignment queries

> The result of `alignof` shall be determined by the source-level alignment guarantees and the selected target, independently of optimization decisions.

Both forms return a compile-time `usize` in bytes.

- `alignof(T)` queries the type's natural alignment.
- `alignof(obj)` queries the static guarantee for a storage location, including any valid explicit alignment. For a pointer binding `p` this concerns the pointer object. A target address test such as `p.is_aligned(32usz)` concerns its current pointee address.
- Resolve and type-check the operand without evaluating it, reading storage, invoking user code, performing a runtime bounds check or materializing an object. A statically invalid projection remains an error. Initial examples use bindings and array projections. The full grammar of admissible location expressions remains open.

For a base guarantee B and a known valid byte displacement D, use `gcd(B, D)`, including `gcd(B, 0) = B`. With an arbitrary index and element stride S, the uniform guarantee is `gcd(B, S)`. Use source-level constant indices for refinement. Optimizer-only facts, register allocation or an accidentally better aligned stack slot cannot change a query result.

```text
type Row = Array<f32, 9>
type Matrix = Array<f32, 33, 9>

@align(64) var m = Matrix.repeat(Row.repeat(0.0f32))
static_assert(bytewidth(Row) == 36usz, "This schedule expects a 36-byte row")
static_assert(alignof(m[1]) == 4usz)
static_assert(alignof(m[32, 8]) == 32usz)
```

Here the profile has 4-byte `f32` size and alignment. The last element starts at byte 1184 in an object of 1188 bytes. Its 32-byte alignment leaves just four accessible bytes. The [worked load proof](../reference_manual/array-values.md#prove-the-entire-footprint) shows why even a perfectly aligned vector instruction can be illegal.
