# Unit and never

[APL overview](../../README.md#language-design-notes) · [Type system](type-system.md) · [Block expressions](expressions.md#block-expressions) · [Function types](functions.md)

**Design direction.** Every well-typed expression has a type. The type tells a caller what it can receive if evaluation completes normally.

| Property | `unit` | `never` |
| --- | --- | --- |
| Number of values | One | Zero |
| Literal | `unit` | None |
| Meaning of a call | Every normal return yields `unit` | There is no normal return |
| Example | `fn(u32) -> unit` writes a register | `fn(u32) -> never` terminates execution |

A function returning `unit` can still fail or run forever. The result type alone cannot guarantee termination.

## Unit

The word `unit` names the type in a type position and its sole value in an expression position. It can appear in bindings, assignments, arguments, tuples and results. An expression of any other normally returning type cannot implicitly discard its value to satisfy a `unit` annotation.

```text
define NOTHING: unit = unit
let done = unit
var status: unit = unit
status = done
status = unit

let record = (100i32, status, true)
let (x, y, z) = record    # i32, unit, bool

type EmptyPair = (unit, unit)
let pair: EmptyPair = (unit, unit)
```

The type `(unit, unit)` also has one value. It remains a two-element tuple with a different type from `unit`. The same distinction applies to `fn() -> unit` and `fn(unit) -> unit`.

### Functions and blocks

```text
fn signal(value: u32) -> unit {
    write_register(value)
    return unit
}

let completed: unit = {
    signal(1u32)
    unit
}

let also_completed = { signal(2u32) }
```

Assume `write_register` returns `unit` and performs an observable write. On normal completion the two blocks write 1 and then 2. They produce identical values. ASC must preserve both writes in order.

**Design direction.** A normally completing block yields its final expression, including when a [semicolon](statement-termination.md#block-values) follows it. An empty block or a block ending in a declaration or assignment statement yields `unit`. A function declared `-> unit` may fall through at the end of a unit-valued body. The decision to permit a missing result annotation is separate.

| Source | Expected result |
| --- | --- |
| `let a = { }` | Infer `unit`. |
| `let b = { let n = 1u32 }` | Infer `unit`. The local binding ends with the block. |
| `let c = { unit }` | Infer `unit`. |
| `let d = { 123i32 }` | Infer `i32`. |
| `let e: unit = { 123i32 }` | Error. The block yields an integer. |
| `let value = { 123i32; }` | Infer `i32`. |
| `let bad: unit = { 123i32; }` | Error. The separator leaves the result intact. |
| `let done = { calculate(); unit }` | Infer `unit` on normal completion. |
| `let f: unit = false` | Error. A Boolean cannot supply the unit value. |
| `status = 0u32` | Error. Assignment requires a compatible value. |

A [configuration guard](compile-time-evaluation.md#static-conditional-compilation) can omit a runtime side effect while preserving the function's `unit` result.

```text
define ENABLE_DEBUG = false

fn setup() -> unit {
    @if_enabled(ENABLE_DEBUG) {
        initialize_debugger()
    }
    unit
}
```

With debugging disabled, this requires no debugger symbol. Enabling it selects the initialization call. Its effects still occur at runtime.

## Never

A function declared `-> never` cannot return normally. ASC should reject a reachable normal exit, including fallthrough and an explicit `return unit`. The first checker can conservatively reject an unproven exit and show the path that led to it.

```text
fn firmware_main() -> never {
    while (true) {
        process_pending_tasks()
        handle_interrupts()
    }
}
```

There is no exit from this loop to the end of the function. An unconditional call to another `-> never` function also ends the normal path. In contrast, the following function reaches its closing brace when `code` is zero.

```text
fn faulty_handler(code: u32) -> never {
    if (code != 0u32) {
        abort()
    }
}
```

Assume `abort: fn() -> never`. The diagnostic should identify the reachable end of `faulty_handler` and the false edge of the condition. The check concerns possible normal exits. It does not require proving that the function will eventually terminate.

### Indirect calls

```text
type FatalHandler = fn(u32) -> never

fn checked_index(index: u32, count: u32, fail: FatalHandler) -> u32 {
    if (index >= count) {
        fail(index)
    }
    return index
}
```

Even with an unknown call target, the signature rules out a normal edge from `fail(index)` to `return index`. On every normal return, `index < count`. Passing a logging callback of type `fn(u32) -> unit` would violate this guarantee. ASC must reject that argument.

### Branch result types

**Proposal for runtime conditional expressions.** In a result position, a path of type `never` supplies no value to the join. Treat `never` as the bottom type there. For matching types, the join preserves the type. The initial model requires distinct normally returning types to be reconciled explicitly.

```text
let index: u32 = if (valid) {
    get_index()
} else {
    panic("Invalid index")
}
```

Assume `get_index` returns `u32` and `panic` returns `never`. Only the first branch reaches the continuation. Apply the same join to a `switch` expression and to both arms of a `@comptime if` expression. [`@if_enabled`](compile-time-evaluation.md#static-conditional-compilation) selects declarations or statements and has no result type to join.

| Left | Right | Join |
| --- | --- | --- |
| `i32` | `never` | `i32` |
| `never` | `f32` | `f32` |
| `unit` | `never` | `unit` |
| `never` | `never` | `never` |
| `i32` | `unit` | Error |
| `i32` | `u32` | Error |

This rule describes expression results. It does not define implicit conversions between function types or manufacture a value of type `never`.

## Representation and effects

**Design direction.** `bitwidth(unit)` and `bytewidth(unit)` are zero. A `unit` binding has no address. One-byte native alignment is a layout proposal. Foreign mappings remain open. A backend may omit the result register.

```text
let obj: unit = unit
let bad = obj.as_ptr()               # Error. No addressable object.
let opaque: rawptr<unit> = null      # Valid opaque raw address
let present: unit? = some(unit)      # Distinct from none
```

[Typed pointers and element containers](pointers.md#construction-and-access) require a positive stride. Reject `Array<unit, N>`, `Array<never, N>` and `ptr<unit>`. A [zero-length array](arrays.md#empty-arrays-and-nesting) of eligible elements can itself be an element. Use `offset_bytes` on a valid [opaque raw address](pointers.md#raw-addresses-and-foreign-storage). [Optional](optional.md) can distinguish two states even when the payload occupies zero bytes.

The [ABI lowering rules](../compiler/calling-conventions.md#preserving-source-semantics) preserve the distinction between `run()` and `run(unit)` after argument storage disappears. A zero-sized object can still have a value. No object can contain a valid value of type `never`.

AIR should preserve the normal successors and effects of each call. A unit-valued write or barrier can require an instruction even when it needs no result register. A call returning `never` has no normal successor, so a value merge needs no incoming operand from that path. Preserve the call's effects and any separately modeled exceptional control flow.
