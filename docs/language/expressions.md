# Expressions, tuples, and bindings

[APL overview](../../README.md#language-design-notes) · [Type system](type-system.md) · [Control flow](control-flow.md)

**Design direction.** Use a tuple to produce several values together, a block to compute a value in a local scope, and a lambda to create a callable. AL has no comma expression. A comma never instructs the compiler to discard the value on the left and yield the value on the right.

## Grouping and construction

| Source | Meaning |
| --- | --- |
| `(x)` | Group the expression `x`. Its type and value are unchanged. |
| `(x, y)` | Construct one tuple containing both values in order. |
| `(x, (y, z))` | Construct a pair whose second element is a pair. |
| `f(x, y)` | Call `f` with two arguments. |
| `f((x, y))` | Call `f` with one tuple argument. |
| `return (x, y)` | Return one tuple value. |
| `let (a, b) = pair` | Destructure one value into two bindings. |

Commas also separate parameters, generic arguments, [array elements](arrays.md#literals-and-extents), [indices](arrays.md#shape-and-indexing) and [struct initializers](structs.md). These are properties of the enclosing grammar. There is no comma entry in the operator precedence table.

### A grammar fragment for pairs and larger tuples

The following proposal distinguishes expressions from patterns. Here `expression` consumes a single expression, including a parenthesized tuple when present. An unparenthesized comma ends that expression.

```ebnf
group         = "(", expression, ")" ;
tuple_expr    = "(", expression, ",", expression, { ",", expression }, ")" ;
tuple_pattern = "(", identifier, ",", identifier, { ",", identifier }, ")" ;
tuple_binding = "let", tuple_pattern, "=", expression ;
```

In an expression position, the first comma at the current parenthesis depth distinguishes a tuple from grouping. For example, `(f(x, y))` groups one call. The comma belongs to the inner argument list. The pattern fragment covers flat bindings only.

### One evaluation, two bindings

A hardware interface may deliver a status word and a payload in a single read. This example assumes that `read_packet()` returns a pair of two `u32` values.

```text
let (status, payload) = read_packet()
if (bit.test(status, 0u32)) {
    consume(payload)
}
```

Evaluate the right-hand side once, then bind elements by position. Lowering this declaration to two calls could consume two different packets. The same rule applies when a tuple arrives through an inlined function.

A tuple may hold different types. With the proposed type spelling below, the first binding is a `u32` and the second is a `bool`.

```text
fn inspect(flags: u32) -> (u32, bool) {
    return (flags, bit.reduce_or(flags))
}

let (original, pending) = inspect(0x10u32)
if (pending) {
    log_flags(original)
}
```

The tuple remains a logical value even if a backend returns its fields in separate registers. Tuple element order specifies which value each binding receives. [Call arguments](functions.md#parameter-modes) evaluate once from left to right. A tuple supplied as one argument remains one value. A general rule for sibling expressions in other contexts remains open.

## Block expressions

A block expression introduces a lexical scope and executes its statements in source order each time control reaches the block. Temporaries declared inside it cannot be named outside that scope.

**Design direction.** On normal completion, a final expression supplies the block's value and type. A [trailing semicolon](statement-termination.md#block-values) preserves that value. A block in a value position must supply a compatible value on every normal exit.

```text
let tile_origin = {
    let tx = x /> 4u32
    let ty = y /> 4u32
    (tx </ 4u32, ty </ 4u32)
}

let (left, top) = tile_origin
```

For `u32` inputs `x = 37` and `y = 18`, this computes `(32, 16)`. The names `tx` and `ty` do not leak into the caller's scope. The line starting with `(` begins a tuple. It cannot extend the complete initializer of `ty` as a call.

A block can also express a sequence of effects inside a [loop test](control-flow.md#blocks-in-conditions). The last expression must have type `bool` if the block supplies the entire condition.

A [`@comptime if` expression](compile-time-evaluation.md#selecting-a-block-expression) must produce its value during compilation. For a runtime value use an ordinary `if` expression. To omit an unavailable declaration or statement from the build, use [`@if_enabled`](compile-time-evaluation.md#static-conditional-compilation) outside value position.

Under the [block rules](unit-and-never.md#functions-and-blocks), `{ }` and `{ unit }` both yield `unit`. A `unit` annotation cannot silently discard a different final value. A block that only exits through a non-returning call has type [`never`](unit-and-never.md#never).

## Lambdas

**Design direction.** A lambda creates a callable value. Its body runs on invocation. An ordinary block runs when execution reaches it. This distinction matters for deferred work and repeated calls.

The lambda below uses only its parameter and literals. It has [function type](functions.md) `fn(u32) -> bool`. A lambda that uses an enclosing runtime local must name it in an [explicit capture list](closures.md#capture-lists).

```text
let has_errors = fn(flags: u32) -> bool {
    return bit.any(flags, 0x0Cu32)
}

let first = has_errors(0x02u32)     # false
let second = has_errors(0x04u32)    # true
```

ASC should preserve a block's scope and result during lowering. It need not introduce a callable or a capture environment to implement an ordinary block.

## Parser and type-checker cases

| Input | Expected behavior |
| --- | --- |
| `let p = (1u32, true)` | Infer a two-element tuple. |
| `let v = 1u32, 2u32` | Reject the bare comma sequence in a single initializer. |
| `let (a, b) = (1u32, 2u32, 3u32)` | Report an arity mismatch. |
| `let (a, b) = 7u32` | Report that the right-hand side is not a tuple. |
| `if ((true, false)) { }` | Reject a tuple in a scalar Boolean context. |
| `let n = { let t = 3u32; t }` followed by `use(t)` | Reject the reference outside the block. |

## Open questions

- Decide the syntax for empty and singleton tuples, trailing commas, nested patterns, and ignored elements.
- Review contextual parameter inference and specify capture lifetimes, ownership and movement across device boundaries.
- Decide the general status of assignment expressions and increment operators separately. Removing comma expressions does not settle either question.
