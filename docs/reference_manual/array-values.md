# Lower fixed arrays without losing shape

[Compiler Reference Manual](README.md) · [AL fixed arrays](../language/arrays.md) · [Placement](../language/alignment.md) · [Programmer example](../programming_guide/array-values.md)

## Resolve before choosing storage

1. Check element eligibility and constant `usize` extents, including zero. Expand transparent aliases and normalize `Array<T, M, N>` to nested array nodes. Intern the element and each ordered extent. Preserve the source spelling for diagnostics.
2. Compute copyability and equality eligibility recursively, even on an empty axis. Compute checked target sizes and strides, including the minimum storage of an [empty row](../language/alignment.md#fixed-array-layout).
3. Resolve the [mode-sensitive signature](../language/overloading.md#asc-lookup-and-asil-queries). Track object placement and loans separately. Keep the array's source identity across indirect passing, storage reuse and scalar replacement.
4. Evaluate a subscript chain as a sequence of projections. Record each [checked index](array-indexing.md) and its axis before combining byte offsets. Preserve evaluation order, including failure before later index effects. A multidimensional store need not copy the intermediate row.

For `Array<f32, 33, 9>`, `m[0, 9]` and `m[1, 0]` both give a candidate flat offset of 9. Only the latter projection is legal. Checking `offset < 297` cannot replace both axis checks. If `next_row()` returns 33, `m[next_row(), next_column()]` must fail without calling `next_column()`.

## Prove the entire footprint

> Alignment guarantees and accessible memory bounds are independent properties. Both must be established before widening a memory access.

Assume `@align(64)` on the matrix, a 4-byte `f32` with natural alignment 4 and a 36-byte row stride. The type still has alignment 4. The object has 1188 bytes. Apply `gcd(64, 36 * y)` at constant rows.

| Row y | 0 | 1 | 2 | 4 | 8 | 16 | 32 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Byte displacement | 0 | 36 | 72 | 144 | 288 | 576 | 1152 |
| Guaranteed alignment | 64 | 4 | 8 | 16 | 32 | 64 | 64 |

A general runtime row index guarantees 4. A dominating proof that y is divisible by four can justify using 16 for code generation on that path. It cannot change a source-level `alignof(m[y])` or [static assertion](../language/compile-time-evaluation.md#static-assertions).

`m[32, 8]` starts at `32 * 36 + 8 * 4 = 1184`. The guarantee is 32 and the remaining space is four bytes. An unmasked 32-byte load would access `[1184, 1216)`. Reject that lowering even with 64-byte base alignment. Use a scalar tail or a mask proven to suppress every inactive access and fault. Masking the result after the load is too late.

A narrower loan can impose a stricter end even in the middle of the object. Prove the footprint inside the authorized interval, not just the allocation. Also check initialization, liveness, race freedom, address space and atomic or volatile restrictions. A [slot loan](array-borrows.md) does not gain access to its neighbors.

## Preserve values and observations

| Candidate | Required evidence or counterexample |
| --- | --- |
| Copy propagation, storage reuse | Subsequent writes to the destination cannot affect an independent source. Preserve addresses observable by valid borrows. |
| Fuse a producer with a consumer | Retain effects, failures, iteration order where observable and cleanup of every constructed owner. |
| Materialize a subset of slots | Unused initializers and destructors can still run. Omit only unobservable work. |
| Replace equality with `memcmp` | Require equivalence in both directions. Signed zero, NaN and equal-location pointers with different bounds defeat common shortcuts. |
| Vectorize comparison | Preserve the first mismatch. Speculating a later comparison that would raise an observable exception is invalid. |

Keep typed equality, comparison order and the active arithmetic contract in ASIL and AIR-H. The [lifetime chapter](borrow-lifetimes.md) covers interrupted consuming traversal. [Runnable examples](../../experiments/README.md#array-values-and-lifetimes) test the layout and equality counterexamples.
