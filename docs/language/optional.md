# Optional values

[Type system](type-system.md) · [Control flow](control-flow.md) · [Ownership](ownership.md) · [Unit and never](unit-and-never.md)

**Design direction.** `Optional<T>` has exactly two alternatives, `none` and `some(value)` with a valid T. The type suffix `T?` is shorthand. Normalize it before type identity, overload lookup and ASIL comparison. Keep the original spelling for diagnostics.

## Construction and absence

```text
let a: Optional<i32> = some(100i32)
let b: i32? = none
let c = some(0.5f32)                 # Optional<f32>
let d: ptr<i32>? = none
let e: rawptr<i32>? = some<rawptr<i32>>(null)

let bad = none                      # Error. Missing payload type.
let wrong: i32? = 100i32            # Error. Use some(100i32).
let unwrapped: i32 = a              # Error. No implicit extraction.
```

`none` needs a locally known optional type. `null` denotes a raw null pointer. An explicit type argument can supply a missing payload type. A direct overload call must establish the argument type before choosing a declaration. With overloads for `i32` and `i32?`, use `process(1i32)` or `process(some(1i32))`. For an absent argument, use a typed binding such as b. Never search candidate overloads to guess a missing inner type.

| State | Meaning |
| --- | --- |
| `none` in `rawptr<i32>?` | No pointer value |
| `some<rawptr<i32>>(null)` | A present raw pointer whose value is null |
| `some(end)` for a [one-past pointer](pointers.md#position-and-bounds) | Present, but no element at that position |
| `some(unit)` | Present, with the sole value of `unit` |
| `Uninit<T>` | Storage with no established T, outside the two-state Optional model |

`Optional<unit>` has two possible values. `Optional<never>` has only `none`. Neither observation adds an implicit conversion or collapses a type during overload lookup.

## Testing and extraction

```text
fn read_or_zero(a: i32?) -> i32 {
    if (a.is_some()) {
        return a.value()
    }
    0i32
}
```

`is_some()` and `is_none()` produce scalar Booleans. Reject `if (a)` even for `bool?`. A present `false` is different from absence. A [header binding](control-flow.md#header-syntax) still needs a separate Boolean test. There is no postfix force operator `!`.

For a copyable payload, `value()` requires `self.is_some()`. A dominating successful test can discharge the check only for the same, unchanged state. An intervening `take()` invalidates that fact. Diagnose a statically established violation. Otherwise retain a checked failure path, or require proof under a [mandatory verification policy](../compiler/memory-verification.md#verification-budgets). Exact failure reporting belongs to the exception design. Presence of an optional pointer never proves dereferenceability.

## Matching and defaults

```text
fn doubled(a: i32?) -> i32 {
    match (a) {
        some(value) => value * 2i32
        none => 0i32
    }
}

let a: i32? = none
let x = a ?? 100i32              # 100
let y = some(0i32) ?? 100i32     # 0
let bad = a ?? 100u32            # Error. Wrong fallback type.
```

Use `match` for exhaustive binding. Evaluate the subject once, introduce the payload name only in its arm and evaluate only the chosen arm. Both alternatives must be covered. Use the ordinary [branch result rule](unit-and-never.md#branch-result-types). The examples specify optional patterns only. The general pattern grammar remains open.

For `a ?? fallback`, evaluate a once. Extract its payload when present and evaluate fallback only on absence. The result is T. The fallback must supply the same T, subject to the normal non-returning branch rule. No implicit conversions occur. In particular `some(false) ?? true` yields `false`. Parenthesize chains until precedence and associativity are specified.

`??` is one token under [maximal munch](lexical-structure.md#maximal-munch). Reject `i32??` in a type position. Write `Optional<i32?>` or `Optional<Optional<i32>>`. Nested absence is observable. For example, an outer `none` can mean a cache miss, while a present inner `none` can record a cached negative lookup. Optional chaining and a postfix expression operator for early return are deferred.

## Ownership of the payload

`Optional<T>` is copyable exactly when T is copyable, even if a particular variable currently contains `none`. Wrapping never lengthens a borrow. A present exclusive pointer remains exclusive.

```text
let n = some(7i32)
let copy = n                      # Both still contain 7

var slot: Buffer<i32>? = some(Buffer<i32>(8usz))
let previous = slot.take()        # previous owns the buffer, slot is none
let next = move(previous)         # previous is unavailable, next owns it
```

- `borrow()` and `borrow_mut()` offer shared and exclusive access to a present payload without copying it. Check presence and respect outstanding loans.
- `take()` on a mutable optional transfers the prior optional state and installs `none`. Taking from `none` returns `none`.
- `replace(value)` installs `some(value)` and returns the previous optional state. Installation of a named exclusive owner requires an explicit move.
- Moving the entire binding invalidates the source. It does not leave a usable empty optional. Only a live, present payload participates in destruction.
- Matching or coalescing a noncopyable owned payload must account for its consumption. Explicitly move the source, take it from a mutable slot, or work on a borrow. Neither a pattern nor `value()` can implicitly duplicate ownership.


For a writable slot containing a resource, `slot.take()` is a natural subject for a consuming match. On the present path the arm owns the payload. On both paths the original slot remains available and empty. A future `Result<T, E>` can carry failure details where absence alone is insufficient. Its design is separate from optional matching.

## Representation

The logical alternatives are stable. The target ABI specifies their encoding. A tagged layout is always an option. A layout may encode absence in a spare representation (a niche) only when no valid payload can use it. A non-null pointer with a reserved encoding can avoid a separate tag. This does not imply a one-word bounded pointer, an all-zero null encoding or the same optimization for nullable raw pointers.

An unrestricted `u32` already uses every 32-bit pattern. AL also preserves observable [NaN payloads](arithmetic-contracts.md) through bit reinterpretation. Reserving an arbitrary `f32` NaN for absence would collide with a legal `some`. For nested optionals each outer distinction needs its own representation. Query the actual layout before sharing storage across an ABI boundary. A source-level equal size never authorizes forging an optional with `bitcast`.
