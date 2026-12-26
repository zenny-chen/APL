# Lower an element borrow or replacement

[Compiler Reference Manual](README.md) · [AL element access](../language/arrays.md#element-access) · [Programmer example](../programming_guide/array-borrows.md)

A fully constructed `Array<T, N>` owns N initialized slots. A checked access to slot i must preserve the owner's lifetime, initialization and storage constraints. A valid index establishes a position. The operation determines the authorized interval and access mode.

## Construct a loan

Assume [index validation](array-indexing.md) succeeded, the array starts at allocation-relative byte B and the positive element stride is S. Define O = B + i × S in mathematical integers.

| Source of a pointer at i | Authorized bytes | Relative element bounds |
| --- | --- | --- |
| Successful `get(i)` or `get_mut(i)` | [O, O + S) | [0, 1) |
| Whole-array borrow moved to i | [B, B + N × S) | [−i, N − i) |

Check span representability and retain the [pointer record](../compiler/memory-verification.md#semantic-record) for each derivation. The mutable forms require writable storage and an exclusive loan. A missed lookup produces no loan. For `first` and `last` and their mutable forms, handle N = 0 before evaluating N − 1. Both ends return `none` for an empty array. Its whole-array view can still have an end cursor.

## Sharing address calculations

Consider two read borrows of a 256-element array at i = 5, with a four-byte stride. The first comes from `get(5u8).value()` and the second from `as_ptr().offset(5sz)`. Both addresses are B + 20. The storage, location and overlap tests all succeed.

| Relative operation | Element borrow | Whole-array cursor |
| --- | --- | --- |
| `bytebnd()` | (0, 4) | (−20, 1004) |
| `offset(-1sz)` | Invalid movement | Slot 4 |
| `offset(1sz)` | Valid end cursor | Slot 6 |
| `offset(1sz).load()` | Invalid dereference | Valid read of slot 6 |
| `offset(251sz)` | Invalid movement | Valid end cursor |

Common subexpression elimination may share B + 20. Track the loan and its evidence separately. Replacing the first borrow with the second would admit a forbidden read. Replacing the second with the first would reject a valid one. At a control-flow join preserve the selected path's bounds, including the result of a bounds query. A union of both intervals cannot justify an access.

## Preserve initialization

1. For a value read through `[]`, require a copyable T. Reject an implicit move of a resource. Suggest `get` for inspection and `get_mut` for a writable borrow.
2. For `replace(i, value)`, check the index, the incoming value and conflicting loans before removing the old owner. On success, install the incoming owner and transfer the old one to the caller exactly once. No observer may see an empty ordinary slot. This rule provides no inter-thread synchronization.
3. Apply the same invariant to paths through casts and reborrows. A destructive `take()` through a pointer cannot leave an ordinary array slot uninitialized. Taking an optional payload leaves a valid `none`. For `Uninit<T>`, track initialization of the inner value separately.

## Regression cases

- Run the two-cursor example with and without address sharing. Query both bounds and check the different outcomes for the neighboring read.
- Keep a loan of a slot live across a conflicting replacement. Reject it. After the last use of that loan, ordinary replacement is possible if all other checks pass.
- Exercise a failing replacement at index N. The old element remains owned by the array. On a successful replacement, verify one eventual release per owner.

See the [array access model](../../experiments/README.md#array-access) for cursor and replacement cases and [memory verification](../compiler/memory-verification.md#optimization-and-evidence) for proof requirements.
