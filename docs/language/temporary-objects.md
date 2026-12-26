# Temporary objects and full expressions

[Ownership](ownership.md#lifetimes-and-escape) · [Parameter modes](functions.md#parameter-modes) · [Escape contracts](escape.md) · [Compiler checks](../reference_manual/borrow-lifetimes.md)

> Temporary objects obey the same ownership, borrowing, and safety rules as named objects. The absence of a name shall never imply the absence of an owner.

## Type identity and object lifetime

A type may have a name or an [ordered structural signature](structs.md#anonymous-signatures). An object of either type may be named or temporary. `let size = struct { width = 8u32, height = 4u32 }` binds a value of anonymous type to a name. A call such as `draw(ref make_rectangle())` may borrow a temporary of a named type. The same lifetime rules cover array literals, constructors and function results.

> A temporary object shall remain alive until the completion of the full expression in which it was created, unless its ownership has been transferred or its lifetime is explicitly governed by another language construct.

## Where cleanup happens

A full expression includes the entire initializer, assignment, standalone expression, return operand or individual evaluation of a control condition. Treat a block's result expression as a result transfer. Establish the destination or result before cleanup. Check that *every borrow carried in it* remains valid for the receiving context.

- Nested calls, parentheses, index projections, tuple fields, argument boundaries and method chains do not by themselves end a full expression. A statement inside a nested block still has its own cleanup boundary.
- A [statement separator](statement-termination.md) separates full expressions even on one line. A continued expression can span many lines. A trailing semicolon cannot discard a block's result or extend an expired loan.
- Evaluate arguments once, left to right. Keep earlier temporaries alive through later arguments and the enclosing expression. Register only successfully constructed objects on paths actually taken.
- At the boundary, destroy remaining temporaries once in reverse order of completed construction. Transfer cleanup with ownership, including into a parameter, result, binding or field. A callee may destroy the value it owns according to its own cleanup scope. Never destroy the same value again at the caller.
- A shorter inferred loan need not shorten observable object lifetime. ASC may eliminate a physical temporary if all effects, identities, loans and destruction remain equivalent.

For `consume(ref make_a(), ref make_b())` the order is build A, build B, call, destroy B, destroy A. If the result feeds an enclosing call, both cleanups follow that use. If B fails to construct, only A has a completed cleanup obligation at the caller. Partial construction follows the [initializer rules](arrays.md#generation). General exception unwinding remains a separate design.

## Calling with an array literal

Consider the three [process overloads](arrays.md#passing-arrays) under the proposed `i32` default. Ordinary materialized temporaries have the mutability of a `let` binding.

```text
process([1, 2, 3, 4])            # The parameter receives the owned value
process(ref [1, 2, 3, 4])        # The array lives through the call
process(ref mut [1, 2, 3, 4])    # Error. No writable location
{
    var scratch: Array<i32, 4> = [1, 2, 3, 4]
    process(ref mut scratch)
}
```

An invisible local is a useful implementation model for the shared borrow. It must not add a source binding, a new copy requirement or a wider scope. For a pointer parameter, explicitly borrow the elements. These functions illustrate that case independently of the overload set.

```text
@noescape(p)
fn read_here(p: ptr<i32>) -> i32 {
    p.load()
}

@borrows(p)
fn identity(p: ptr<i32>) -> ptr<i32> {
    p
}

let x = read_here([1, 2, 3, 4].as_ptr().offset(2sz))
let y = identity([1, 2, 3, 4].as_ptr()).offset(2sz).load()
```

Both results are 3. The offset pointer has bounds `(-2sz, 2sz)`. The second expression returns a pointer from the inner call. Its dependency on the same live temporary permits the final load. `identity` cannot promise `@noescape(p)`.

## Escaping through another value

```text
let owned = [1i32, 2i32]
let p = owned.as_ptr()                          # Owner remains live
let a = [1i32, 2i32].as_ptr()                   # Error. Backing array expires here.
let b = identity([1i32, 2i32].as_ptr())         # Error. Returned view still borrows it.
let c = [1i32, 2i32].as_slice()                 # Error. A slice is also a loan.
let d = struct { data = [1i32, 2i32].as_ptr(), count = 2usz }  # Error in data
```

Reject any escape beyond the initializer in the last four cases. For example, `a.load()` in the next statement is too late. Moving `d` moves its pointer field, leaving the backing owner's deadline unchanged. By contrast `let packet = struct { data = [1i32, 2i32] }` owns its array field.

A return, global assignment, closure, deferred action or submitted job cannot preserve access simply by preserving a descriptor. These examples assume `draw` takes a shared borrow of the indicated structural type and retains no references.

```text
draw(ref struct { width = 8u32, height = 4u32 })    # Valid through draw

fn bad_result() -> ptr<i32> {
    identity([1i32, 2i32].as_ptr())                 # Error. Borrow would outlive the array.
}
```

Follow the [escape path](escape.md#escape-paths) through projections and captures. An implementation's decision to pool a literal cannot make an otherwise invalid borrow legal.

## Traversal scope

```text
foreach item in [1i32, 2i32, 3i32] {
    if (item == 2i32) { continue }
    visit(item)
}
```

`foreach` evaluates its source once. Its traversal scope keeps the source and any backing temporaries required by the traversal alive through the loop, including the final iterator cleanup. For example, traversing a slice borrowed from a temporary needs the backing array too. This rule grants no right to retain a borrow after the loop.

A local `continue` ends the current binding and its body cleanups. It keeps the collection alive. Exhaustion, `break`, an outward labeled transfer and `return` clean all scopes they exit, inner first. `foreach mut` still needs writable storage. [Move traversal](arrays.md#consuming-traversal) takes ownership at entry, superseding source cleanup. See [defer](defer.md#cleanup-order) for pending actions.

Asynchronous work has a different deadline. A traversal or full expression may finish while another agent still uses a view. Require [proof of release](escape.md#waiting-inside-a-full-expression) before its backing storage expires.
