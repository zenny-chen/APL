# Conditions and scoped bindings

[APL overview](../../README.md#language-design-notes) · [Boolean type](type-system.md#boolean-type) · [Expressions](expressions.md) · [Bit operations](bit-operations.md)

**Design direction.** Each `if` and `while` test requires a scalar `bool`. A header may introduce a local binding before the test. The declaration and the Boolean expression are distinct parts of the header.

An ordinary `if` requires both branches to pass semantic checks. Use [`@comptime if`](compile-time-evaluation.md#static-conditional-compilation) when only the selected branch should need declarations for the current build. Both forms require valid syntax throughout.

## Header syntax

The working syntax uses a semicolon to separate the binding from the test. This separator does not determine the general statement-termination rules of AL.

```ebnf
header      = "(", [ binding, ";" ], expression, ")" ;
binding     = "let", identifier, [ ":", type ], "=", expression ;
if_stmt     = "if", header, block, [ "else", (block | if_stmt) ] ;
while_stmt  = "while", header, block ;
```

This fragment covers a single name. A parser can recognize the optional binding by its leading `let`. Type checking then verifies the final expression. Destructuring in a header is a possible extension.

## An if binding

```text
if (let status = read_status(); bit.test(status, 0u32)) {
    handle_ready(status)
} else {
    record_wait(status)
}
```

1. Evaluate `read_status()` once and bind its result to `status`.
2. Evaluate the test using that value.
3. Execute the selected branch. Both branches can use the same snapshot.
4. End the header binding's scope when the entire conditional ends.

This matters for a volatile or read-to-clear register. Repeating the read inside a branch could observe a different status or consume another event.

## A while binding

```text
while (let count = pending_count(); count != 0u32) {
    if (retry_needed(count)) {
        continue
    }
    dispatch(count)
}
```

Assume `pending_count()` returns `u32` and `retry_needed()` returns `bool`. Each visit to the header creates a fresh binding, including the visit that terminates the loop. The body shares that visit's value. A `continue` returns to the initializer. A `break` exits without another read. The binding is out of scope after the loop.

| Visit | Read result | Test | Action |
| ---: | ---: | --- | --- |
| 1 | 4 | true | Assume retry is required. Continue. |
| 2 | 2 | true | Assume retry is unnecessary. Dispatch 2. |
| 3 | 0 | false | Exit without dispatch. |

The expected trace contains three reads and one dispatch. A lowering that hoists the initializer before the loop or branches from `continue` directly to the previous test changes the program.

## Blocks in conditions

Use a block when the test needs several ordered actions. Assume `i` is a mutable `u32` initialized to zero.

```text
while ({
    let previous = i
    i += 1u32
    previous < 3u32
}) {
    observe(i)
}
```

Under the [proposed block result rule](expressions.md#block-expressions), the body observes 1, 2, and 3. The final failed test still increments `i` to 4. The name `previous` belongs to the block and is unavailable in the loop body. Use a header binding instead when the body needs the name.

## Accepted and rejected conditions

Assume `x: i32`, `b: bool`, and `ready()` returns `bool`.

| Source | Result |
| --- | --- |
| `if (b) { }` | Valid scalar Boolean. |
| `if (!b) { }` | Valid negation. |
| `if (x != 0) { }` | Valid comparison. The literal takes the expected integer type in this example. |
| `while (ready()) { }` | Valid Boolean call. |
| `if (let ok = ready(); ok) { }` | Valid binding and test. |
| `if (x) { }` | Error. An integer has no implicit truth value. |
| `if (!x) { }` | Error. Logical negation requires a Boolean. |
| `while (let a = x + 1) { }` | Error. The separate test is missing. |
| `if (let ok = ready()) { }` | Error even though the initializer is Boolean. |
| `if (let a = x; a) { }` | Error. The final expression is an integer. |

## Optional values

Use `if (let x = lookup(); x.is_some())` to test an optional with a separate Boolean expression. Use [`match`](optional.md#matching-and-defaults) for exhaustive payload binding. An optional alone never supplies a condition.

## Per-invocation control flow

In an [SPMD entry](spmd.md), an ordinary conditional selects a path per invocation. Reaching a workgroup barrier from only a subset of required participants can invalidate a schedule. See [divergence and synchronization](spmd.md#divergence-and-synchronization).

## Normal exits

A call through [`fn(u32) -> never`](unit-and-never.md#indirect-calls) terminates the current normal path, even when the callee is unknown. A call returning `unit` can continue. For a runtime conditional used as an expression, see the [proposed branch result rules](unit-and-never.md#branch-result-types).

## Open questions

- Should the binding position accept a tuple pattern or several declarations?
- How should a header spell [explicit shadowing](scope-and-visibility.md#explicit-shadowing) of an eligible outer object?
- How should more general pattern forms extend the initial optional `match` arms?
