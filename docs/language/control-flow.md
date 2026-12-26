# Control flow and scoped bindings

[APL overview](../../README.md#language-design-notes) · [Boolean type](type-system.md#boolean-type) · [Expressions](expressions.md) · [Bit operations](bit-operations.md)

**Design direction.** Each `if` and `while` test requires a scalar `bool`. A header may introduce a local binding before the test. The declaration and the Boolean expression are distinct parts of the header.

An ordinary `if` checks both arms. Use [`@if_enabled`](compile-time-evaluation.md#static-conditional-compilation) to exclude unavailable declarations or statements from a build. Use [`@comptime`](compile-time-evaluation.md#blocks-conditions-and-loops) to require evaluation during compilation. Every arm must parse.

[Loops](#loop-forms) · [Switch](#switch-and-match) · [Labels](#structured-labels) · [Cleanup](defer.md) · [Unrolling](../compiler/loop-expansion.md)

## Header syntax

A binding in an `if` or `while` header requires one semicolon before the test. A three-part `for` header requires two semicolons. [Line breaks](statement-termination.md#required-header-separators) cannot replace them. Use `{}` for an empty body. An isolated `;` is invalid.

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

Under the [block result rule](expressions.md#block-expressions), the body observes 1, 2, and 3. The final failed test still increments `i` to 4. The name `previous` belongs to the block and is unavailable in the loop body. Use a header binding instead when the body needs the name.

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

## Loop forms

Use parentheses around Boolean tests and braces around bodies. A newline before the required body, an attached `else` or the `while` tail of a `do` loop preserves the construct. A standalone `while` starts a loop of its own. Both `while` and the tail of `do`–`while` require scalar `bool`. An `else if` chain tests in order and executes at most one arm. A value-producing `if` needs a final `else` and a compatible [result](unit-and-never.md#branch-result-types). There is no implicit integer, pointer or optional truth test.

```text
do {
    process_packet()
} while (has_more_packets())

for (var i = 0u32; i < count; i += 1u32) {
    if (skip(i)) { continue }
    visit(i)
}
```

`do` executes its body at least once. Its tail test runs after leaving the body, so it cannot see body locals. The three-part `for` initializes once. Its initializer binding covers the test, update and body and expires on loop exit. Require a Boolean test. The update can assign, use a compound assignment or call a function. Commas cannot sequence operations in a header. Spell an unconditional loop `while (true)`. Reject `for (;;)`.

| Loop | First action | Destination of `continue` after iteration cleanup |
| --- | --- | --- |
| `while` | Initialize any header binding, then test | Repeat the entire header |
| `do … while` | Enter the body | Evaluate the tail test |
| Three-part `for` | Initialize, then test | Run the update once, then test |
| Range `for` | Evaluate the range | Check for a next element, then advance or finish |
| `foreach` | Evaluate the collection and start traversal | End the current element binding and advance |

`break` exits the targeted loop without its next advance, update or test. A labeled transfer runs the [cleanups](defer.md#cleanup-order) of **every** exited scope before reaching its destination. Loops skipped by an outward transfer do not run their updates. A provably non-exiting loop has no normal successor. See [`never`](unit-and-never.md).

### Range loops

A [range value](ranges.md) can appear directly after `in`. A multidimensional domain supplies one coordinate tuple per visit. In `for (x, y) in domain` the pattern binds the two coordinates of a rank-two domain. The pattern is specific to this iteration header. The `if` and `while` binding grammar is unchanged.

```text
for i in 0usz..<width { visit(i) }
for i in 1u32..=4u32 { emit(i) }
for i in (0u32..<8u32).step(2u32) { emit(i) }
for i in (0u32..<4u32).reversed() { emit(i) }
```

At construction, evaluate the lower bound, upper bound and any explicit step once in source order. This also applies to runtime expressions and empty traversals. Use compatible integer bounds with no implicit promotion. Each visit binds an immutable index of the range's element type. When iterating an already constructed range, use its captured bounds. The default step is one. Reject a zero step before traversal, even when the range is empty.

For a positive step `s`, visit the mathematical values `lo + k × s` in increasing order of the nonnegative integer `k`. The two [range tokens](lexical-structure.md) determine the stopping condition.

| Spelling | Visit while | When `lo == hi` |
| --- | --- | --- |
| `lo..<hi` | `value < hi` | No visits |
| `lo..=hi` | `value <= hi` | One visit |

Both ascending forms are empty if `lo > hi`. A closed range includes its upper endpoint only if the stride reaches it. `.reversed()` visits the same elements in reverse order. The examples above visit the first `width` indices, then 1 through 4, then 0, 2, 4, 6, then 3, 2, 1, 0.

#### Full-width iteration

```text
for i in 0u8..=255u8 {
    process(i)
}
```

**A complete traversal must supply exactly 256 values of type `u8`**, from 0 through 255 in order, once each. The count need not fit in the element type. The same guarantee holds for `lo..=hi` when two `u8` variables yield these bounds. Terminate after the last visit. Never expose a wrapped successor, execute an extra iteration or require an out-of-range source value.

| Source | Complete traversal |
| --- | --- |
| `0u8..<255u8` | 255 visits, ending at 254 |
| `254u8..=255u8` | 254, 255 |
| `255u8..=255u8` | 255 only |
| `255u8..<255u8` | Empty |
| `0u8..<256u8` | Invalid. The [literal](integer-types.md#literal-checks) `256u8` is unrepresentable. |

ASC may test before incrementing, use a wider internal counter, unroll or vectorize the loop. Every implementation must preserve the index type, ordered effects and control flow. It must avoid illegal overflow, invalid accesses, extra observable accesses and spurious failures, including on inactive lanes. Explicit [expansion requirements](../compiler/loop-expansion.md#unroll-forms) still apply.

After [iteration cleanup](defer.md#cleanup-order), `continue` at 255 finishes the full-width loop. A `break` leaves its target without another advance. Labeled transfers retain their original lexical destinations. See the [lowering and trace cases](../compiler/loop-expansion.md#range-lowering) for examples. A [value contract](range-contracts.md) can use the same two endpoint forms with compile-time bounds.

### Collection traversal

Evaluate the collection expression once. The traversal form states the element access required on each visit.

| Header | Element binding | Constraint |
| --- | --- | --- |
| `foreach item in items` | Read borrow | Observe the element through this binding |
| `foreach mut item in items` | Mutable borrow | Requires writable access and a compatible loan |
| `foreach copy item in items` | Independent copy | Requires a copyable element |
| `foreach move item in items` | Ownership transfer | Requires a traversal that can relinquish the element |

A copy of a pointer keeps its access restrictions. Moving an element must not leave a second live owner. On early exit, clean up the current binding and the traversal state, respecting which values have already moved. The container's protocol must account for unvisited elements. Reject structural mutation that invalidates an active traversal. Updating an element through `mut` does not authorize reallocating the collection. Apply the [ownership rules](ownership.md) on all paths.

The traversal owns a [cleanup scope](temporary-objects.md#traversal-scope) for the source and backing temporaries. A local `continue` keeps that scope active. For [fixed arrays](arrays.md#consuming-traversal), `foreach move` consumes the whole source before the first visit. A transfer leaving the traversal cleans the current binding if still owned and the unvisited suffix. No exit restores a partially consumed array.

## Switch and match

Evaluate a `switch` subject once. Each arm has a braced body with its own scope. The first design covers signed and unsigned integers (including `isize` and `usize`), `bool`, `char` and enum values. It excludes floating-point, pointer, string and aggregate subjects. Use [`match`](optional.md#matching-and-defaults) to unpack an optional.

```text
let width = switch (opcode) {
    case 0u32 => { 0u32 }
    case 1u32, 2u32 => { 4u32 }
    case 3u32..=7u32 => { 8u32 }
    default => { invalid_opcode(opcode) }
}
```

Assume `opcode: u32` and `invalid_opcode` returns `never`. The result has type `u32`. Require constant case values and range endpoints compatible with the subject. Commas group alternatives. Diagnose duplicate values, overlapping ranges, a value inside an earlier range or multiple defaults. A value-producing switch must cover the entire domain, with a `default` unless coverage is proved. All normally completing arms must agree on the result type. A `never` arm supplies no result.

A selected arm ends automatically at its closing brace. There is no fallthrough keyword or transfer to the next arm. A switch supplies **no** `break` or `continue` target. For example, in the loop below, opcode 0 exits the loop and opcode 1 proceeds to its next header test.

```text
while (pending()) {
    switch (next_opcode()) {
        case 0u32 => { break }
        case 1u32 => { continue }
        default => { process() }
    }
    record_completion()
}
```

Only the default path reaches `record_completion()` here. ASC can [warn about a redundant-looking break](../compiler/diagnostics.md#control-targets-and-evaluation-failures). Without an enclosing loop, that bare `break` is an error.

## Structured labels

```ebnf
label_reference    = "@", "label", "(", label_literal, ")" ;
labeled_statement  = label_reference, (loop | block) ;
break_statement    = "break", [ label_reference ] ;
continue_statement = "continue", [ label_reference ] ;
```

Start a transfer's `@label` reference on the [same line](statement-termination.md#control-transfers) as `break` or `continue`. Use one direct, nonempty string literal whose contents satisfy the [identifier shape](identifiers.md#proposed-initial-grammar). Reject whitespace, escapes, interpolation, computed names and references to constants. Resolve the name statically in a separate label namespace. A local variable named `row` cannot hide `@label("row")`.

```text
@label("search") {
    @label("row") for y in 0usz..<height {
        for x in 0usz..<width {
            if (invalid_row(y)) { continue @label("row") }
            if (found(x, y)) { break @label("search") }
            visit(x, y)
        }
        finish_row(y)
    }
    report_miss()
}
```

There is no unrestricted `goto`. A skipped row omits `finish_row`. A hit exits both loops and the enclosing block, skipping `report_miss`. Each transfer resolves to a single enclosing target within the current callable.

| Use | Rule |
| --- | --- |
| Bare `break` or `continue` | Nearest enclosing loop, even inside a switch or a labeled plain block |
| `break @label("search")` | Exit the named enclosing block or loop |
| `continue @label("row")` | Continue the named enclosing loop according to its loop form |
| `continue @label("search")` | Error. A plain block has no next iteration |
| Same name on two simultaneously enclosing constructs | Error. No label shadowing, including with `@shadow` |
| Reuse after leaving the earlier construct | Allowed, including in disjoint sibling blocks |
| Jump into a block, to a sibling, to a completed target or across a function or lambda boundary | Error |
| `break @label("search") some(i)` | Error. Value-carrying breaks are deferred |

## Optional values

Use `if (let x = lookup(); x.is_some())` to test an optional with a separate Boolean expression. Use `match` for exhaustive payload binding. Evaluate the subject once and restrict each payload name to its arm.

```text
match (lookup()) {
    some(value) => consume(value)
    none => report_miss()
}
```

## Per-invocation control flow

In an [SPMD entry](spmd.md), an ordinary conditional selects a path per invocation. Reaching a workgroup barrier from only a subset of required participants can invalidate a schedule. See [divergence and synchronization](spmd.md#divergence-and-synchronization).

## Normal exits

`return` targets the current function or lambda. Start a returned expression on the same line as `return`. Use `return (` to open a multiline expression. Evaluate the result once, check its type and ownership, preserve it through [scope cleanup](defer.md#return-values) and then transfer to the caller. For a `unit` result, a bare `return` exits early and `return unit` makes the value explicit. A normally completing `unit` body may also reach its end. A `never` function admits no reachable normal return. Return and loop transfers cannot escape from a deferred body.

A call through [`fn(u32) -> never`](unit-and-never.md#indirect-calls) terminates the current normal path, even when the callee is unknown. A call returning `unit` can continue. For a runtime conditional used as an expression, see the [proposed branch result rules](unit-and-never.md#branch-result-types).

## Open questions

- Should the binding position accept a tuple pattern or several declarations?
- How should a header spell [explicit shadowing](scope-and-visibility.md#explicit-shadowing) of an eligible outer object?
- How should more general pattern forms extend the initial optional `match` arms?
