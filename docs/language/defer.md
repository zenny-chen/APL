# Scoped cleanup with `defer`

[Control flow](control-flow.md) · [Ownership](ownership.md) · [Captures](closures.md#capture-lists) · [Critical sections](volatile-and-mmio.md#critical-sections)

**Design direction.** Executing `defer` registers a block in the current lexical scope. The block runs once when execution leaves that scope on a supported exit. A path that skips the statement registers nothing. A loop body registers fresh work on each visit.

## Binding and evaluation

```text
fn report() -> unit {
    var count = 10u32
    defer { log(count) }
    defer [copy count] { log(count) }
    count = 20u32
}
```

Assume `log` records a value. The trace is **10, 20**. The second action runs first and uses its registration-time snapshot. The first action resolves the name lexically at the `defer` site and reads the current value on exit. Shadowing in another scope cannot redirect that read. A call such as `defer { log(read_status()) }` reads the register at cleanup. To read it now, bind the result first and capture a copy.

```ebnf
defer_statement = "defer", [ capture_list ], block ;
```

The optional list reuses the [lambda capture grammar](closures.md#capture-lists). When present, it must account for every referenced outer runtime local, exactly once. Constants need no capture. Use names only. Bind a computed expression separately before registration. There is no capture-all shorthand.

| Form | At registration | Until the action finishes |
| --- | --- | --- |
| `defer { use(x) }` | Resolve the binding | Preserve its validity for the pending access. Compatible updates remain visible. |
| `defer [copy x] { use(x) }` | Copy a copyable value | Changes to the original binding do not change the snapshot. Respect any loans carried by the copy. |
| `defer [ref x] { use(x) }` | Establish a read borrow | Prevent conflicting writes, moves or invalidation. |
| `defer [ref mut x] { update(ref mut x) }` | Establish a mutable borrow | Require writable access and enforce its exclusivity. |
| `defer [move x] { release(move(x)) }` | Transfer ownership to the action | The original binding cannot use the moved value. Account for its destruction exactly once. |

Check the deferred use along every path that executes the action. Reject a move, destruction or invalidation that leaves a pending use without a valid object. An apparent last use in the surrounding code cannot end a loan still needed by a deferred action.

Capture mode and [argument mode](functions.md#parameter-modes) are independent. In the table, `update` takes an exclusive borrow and `release` consumes its input. Capturing a pointer cannot keep its backing [temporary](temporary-objects.md) alive. A deferred expression constructs its own temporaries when it runs.

## Cleanup order

Maintain one logical cleanup stack per activation. Register deferred blocks and automatic destruction obligations in execution order. On exit, walk the exited scopes from inner to outer. Run pending entries in reverse registration order within each scope. A moved owner no longer carries its old destruction obligation. ASC may lower these actions to shared cleanup blocks or inline them. No particular runtime stack representation is required.

| Exit | Work to run |
| --- | --- |
| End of block | Entries belonging to that block |
| `continue` | Entries through the current iteration of the targeted loop, then its update, advancement or test |
| `break` | Entries through the construct exited by the transfer |
| Labeled transfer | Every exited scope, including intervening loop bodies. Keep the enclosing scopes that remain active. |
| `return` | All pending entries in this callable after preparing the result |

A critical region must restore its saved state even across a labeled transfer. Cleanup registered inside the region runs before leaving it and obeys the region's effect restrictions.

```text
@label("rows") for y in 0usz..<2usz {
    defer { end_row(y) }
    for x in 0usz..<2usz {
        defer { end_cell(x) }
        if (y == 0usz) { continue @label("rows") }
        break @label("rows")
    }
}
```

The trace is `end_cell(0)`, `end_row(0)`, `end_cell(0)`, `end_row(1)`. Neither iteration reaches column 1. No cleanup remains pending after the labeled break.

## Return values

```text
fn finish() -> u32 {
    var count = 7u32
    defer { log(count) }
    defer { count += 1u32 }
    return count
}
```

Evaluate the return expression exactly once and preserve the result. Here the saved value is 7. The inner action increments `count`, the next logs 8 and the caller receives 7. A returned borrow must still be valid after all cleanup. Reject returning a moved owner if an action still needs the original binding.

## Boundaries

- The deferred block must complete locally. It cannot return from its enclosing function or break or continue to an external target. A local loop can still use its own transfers.
- Nested `defer` is outside the first design. Exception unwinding and a cleanup that itself fails await the exception model.
- [Required evaluation](compile-time-evaluation.md#blocks-conditions-and-loops) executes the same cleanup order in the evaluator. Deferred actions there must be computable at compile time. For example, the logging calls above require runtime I/O and cannot run in a `@comptime` invocation.
- [Disabled source](compile-time-evaluation.md#selection-rules) registers no actions. Loop expansion must preserve the registration point, captures, ordering and per-iteration lifetimes.
