# Lambdas and explicit capture

[APL overview](../../README.md#language-design-notes) · [Function types](functions.md) · [Expressions](expressions.md#lambdas) · [Definitions](definitions.md)

**Design direction.** A lambda lists every enclosing runtime local it uses, together with the capture mode. A reader can inspect that list to see the lambda's direct dependencies on its enclosing locals. Calls inside the body may have additional effects.

Capture lookup uses the [definition site](scope-and-visibility.md#point-of-binding). A later local cannot supply an earlier capture. [Lexical arithmetic settings](attributes.md#calls-lambdas-and-static-selection) remain attached to the body without adding a runtime capture.

## Plain functions and capturing lambdas

```text
define LIMIT = 100i32

let above: fn(i32) -> bool = fn(x: i32) -> bool {
    return x > LIMIT
}

var threshold = 100i32
let snapshot = fn[copy threshold](x: i32) -> bool {
    return x > threshold
}

threshold = 200i32
let first = snapshot(150i32)    # true
let second = above(150i32)      # true
```

The first lambda has no runtime environment. It uses a [compile-time definition](definitions.md) and can bind to a plain `fn` type. The second captures the value 100 when the lambda is created. Reassigning the outer variable leaves that snapshot intact. Under the proposed representation, a capturing lambda has its own concrete closure type, even if an optimizer can eliminate the environment.

A runtime `let` still requires a capture when its initializer happens to fold to a constant. Capture checking uses the language's rules for constant eligibility. Changing optimization level cannot make an omitted capture legal.

## Capture lists

[Deferred cleanup](defer.md#binding-and-evaluation) shares the explicit capture modes below. A `defer` block without a list binds names lexically and reads their values on exit. A lambda has no corresponding default capture.

**Working syntax.** Place the list between `fn` and the parameter list. Omit the list when there are no captures.

```ebnf
capture_list = "[", capture, { ",", capture }, "]" ;
capture      = mode, identifier ;
mode         = "copy" | "ref", [ "mut" ] | "move" ;
```

| Mode | Intended meaning | What ASC must check |
| --- | --- | --- |
| `copy x` | Store a snapshot of the value at creation | The value supports copying |
| `ref x` | Read through a shared reference | The referent stays valid during use |
| `ref mut x` | Update the original through a mutable reference | Mutation is permitted and conflicting access is excluded |
| `move x` | Transfer ownership into the environment | The move is legal and later uses respect ownership |

The design reserves all four modes. Apply the [ownership and escape rules](ownership.md#lifetimes-and-escape) to each captured binding. An escaping closure cannot extend a loan through a copied pointer. A copy of a reference-bearing value does not imply a deep copy of its referents.

```text
let threshold = read_threshold()
let config = read_config()
var counter = 0u32

let callback = fn[copy threshold, ref config, ref mut counter](x: i32) -> bool {
    counter += 1u32
    return x > threshold && config.enabled
}

let accepted = callback(150i32)
```

Assume `threshold: i32` and `config.enabled: bool`. With a threshold of 100 and an enabled configuration, the call yields `true` and increments the original counter once. The binding `callback` stays fixed. The example uses its captured mutable reference to update a separate object. Concurrent invocation would require proof of compatible access to the captured state. [Escape analysis](escape.md#escape-paths) follows any retained reference across a worker or device handoff.

### Cases for the front end

Each row assumes an enclosing runtime binding `let limit = 100i32` and the definitions of `LIMIT` and `snapshot` above.

| Source | Expected outcome |
| --- | --- |
| `fn(x: i32) -> bool { return x > LIMIT }` | Plain function value. No capture is required. |
| `fn(x: i32) -> bool { return x > limit }` | Error. The runtime local is missing from the list. |
| `fn[copy limit](x: i32) -> bool { return x > limit }` | A closure with a snapshot of `limit`. |
| `fn[=]() -> i32 { return limit }` | Error. There is no default capture by value. |
| `fn[&]() -> i32 { return limit }` | Error. There is no default capture by reference. |
| `fn[ref mut limit]() -> unit { limit = 0i32 }` | Error. The outer binding is immutable. |
| `let f: fn(i32) -> bool = snapshot` | Error. A plain function value cannot carry the required environment. |

For a missing capture, the IDE can point both to the use and to the outer declaration. The choice between a snapshot and a live reference can change behavior. A repair should leave that choice to the author.

## Contextual inference

**Proposal.** If the expected type supplies one complete call signature, use it to infer omitted lambda parameter and result types.

```text
type Predicate = fn(i32, f32) -> bool

let positive: Predicate = fn(x, y) {
    return x > 0i32 && y > 0.0f32
}
```

Here the annotation supplies `i32`, `f32` and `bool`. This proposal does not infer a capture list. A lambda without enough local type information can request an annotation through a diagnostic.

## Environment and lowering

For `fn[copy a, copy b](x: i32) -> i32 { return a * x + b }`, a possible AIR transformation gives the entry point an extra environment parameter.

```text
environment = (a: i32, b: i32)
entry(env, x) = env.a * x + env.b
invoke(f, x) = entry(f.environment, x)
```

This sketch describes access to captured data. It leaves storage and ABI to the target. An inlined call can keep copied fields in SSA values. An escaping closure may need longer-lived storage. Neither case requires a specific two-pointer layout or an unconditional heap allocation. See [ABI lowering](../compiler/calling-conventions.md#which-calls-may-change-convention) for the constraints on escaping callables.

On a GPU, a copied value proven uniform within a subgroup may fit a scalar register. A varying value may need per-lane storage. References must preserve address space, aliasing and lifetime constraints. Capturing by value alone establishes no uniformity guarantee.

**Open decisions.** Consider an erased `closure(i32) -> bool` interface for values with different environment types. Specify invocation permissions, ownership, destruction, escape checks and host/device transfer before adopting that spelling. ASIL could expose ordered capture records with the original binding ID, type and mode independently of physical layout.
