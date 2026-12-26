# Attributes and lexical scope

[Design index](../../README.md#language-design-notes) · [Scopes and visibility](scope-and-visibility.md) · [Arithmetic contracts](arithmetic-contracts.md) · [Compiler model](../compiler/semantic-analysis.md)

**Design direction.** Attach an attribute to the entity it governs. Inheritable fields follow lexical nesting. Leaving the scope automatically restores the enclosing settings. AL needs no manual push or pop directives.

## A file and its declaration groups

```text
@file(
    arithmetic(round = nearest_even, contract_fma = off)
)

module graphics.renderer

define ENABLE_FMA = arithmetic(contract_fma = allow)

@ENABLE_FMA {
    pub fn shade(x: f32, y: f32) -> f32 {
        x * y + x
    }

    pub fn bloom(x: f32, y: f32) -> f32 {
        x * y + y
    }
}

pub fn depth(x: f32, y: f32) -> f32 {
    x * y + x
}
```

The source file supplies an implicit outer scope. At most one `@file(...)` may appear before `module`. Omission inherits any applicable build defaults. [Atomic orders](memory-ordering.md#lexical-atomic-contracts) require a source argument or explicit lexical setting. The file header affects this file alone, including applicable declarations later in the file. Other files in the same module and imported modules retain their own settings.

A file header may use built-in attributes and predefined descriptors already visible in the compilation environment. Later declarations and ordinary imports cannot supply header values. An imported descriptor becomes available for subsequent uses after import. There is no forward declaration of a descriptor.

A top-level attributed group is a **declaration block**. It accepts declarations, including nested attributed groups. It introduces an attribute scope while keeping the enclosing name scope. Both `graphics.renderer.shade` and `graphics.renderer.bloom` remain ordinary module members. Their overloads join the same sets as declarations outside the group. A duplicate definition across groups is still a duplicate. The block has no runtime statements or result. `depth` inherits `off` again.

In contrast, an executable [block expression](expressions.md#block-expressions) creates a local name scope. Its final expression supplies the value when used in value position.

## Inheritance and precedence

For inheritable settings, resolve fields independently, from the least specific source to the most specific. [Value contracts](range-contracts.md) attach to a subject. An inner setting cannot relax a storage invariant.

1. Language defaults.
2. Compilation defaults for this target and build.
3. File attributes.
4. Enclosing declaration blocks, outermost first.
5. The function's own settings.
6. Nested executable blocks, outermost first.
7. An explicit operation, such as `add.rne` or `fma`, for the semantics it specifies.

A named descriptor expands at the position of its application. A layer overrides only fields it supplies. Duplicate assignments to the same field on one entity are errors, even through two different descriptors. Diagnose an incompatible mandatory guarantee rather than silently relaxing it. Optimization hints can guide code generation only within the permitted semantics.

```text
define ENABLE_FMA = arithmetic(contract_fma = allow)

@arithmetic(round = toward_zero, contract_fma = off)
fn evaluate(a: f32, b: f32, c: f32) -> f32 {
    let x = a * b + c
    let y = @ENABLE_FMA {
        let t = a * b + c
        let u = @arithmetic(round = nearest_even) {
            t / b
        }
        t + u
    }
    x + y
}
```

| Operation | Rounding | Contraction policy |
| --- | --- | --- |
| Initializer of `x` | RTZ | Off |
| Initializer of `t` | RTZ | Allow |
| Division inside `u` | RNE | Allow |
| `t + u` | RTZ | Allow |
| `x + y` | RTZ | Off |

The example illustrates scope. The caller must separately ensure a valid divisor if its contract requires one.

## Named descriptors

```text
define PRECISE: attribute = arithmetic(
    round = nearest_even,
    contract_fma = off
)

@PRECISE
fn multiply(x: f32, y: f32) -> f32 {
    x * y
}
```

An `attribute` is a compile-time-only descriptor. Its type can be inferred. It stores **only explicit fields**. In the previous example `ENABLE_FMA` contains no rounding mode, so applying it never imports the definition site's rounding mode. The **effective attribute set** is the result after resolving all enclosing layers.

A descriptor has no runtime storage, address, mutable binding or implicit capture. `define` must compute it at its definition. A compile-time function can consume or produce a descriptor only during required evaluation. The precise syntax for exporting descriptors, using descriptor factories and setting attributes on individual expressions remains under review.

## Calls, lambdas and static selection

An attribute on a caller affects operations in the caller, including argument expressions. The body of a named callee keeps the arithmetic environment of its definition. Inlining, specialization and link-time optimization must preserve that distinction.

A lambda likewise inherits its definition site's arithmetic settings. No runtime closure field is necessary.

```text
let quotient = @arithmetic(round = toward_zero) {
    fn(x: f32, y: f32) -> f32 { x / y }
}

let result = @arithmetic(round = nearest_even) {
    quotient(1.0f32, 10.0f32)
}
```

The division uses RTZ. Its binary32 result is `0x3DCCCCCC`. An RNE division would produce `0x3DCCCCCD`. Moving the division into the caller must preserve RTZ.

A selected [`@if_enabled` branch](compile-time-evaluation.md#selection-rules) inherits the surrounding environment. A nested override stops at its closing brace. An inactive branch still has to parse but cannot contribute attributes or semantic dependencies. Evaluation at compile time honors the same contract as execution on the selected target.

## Applicability and diagnostics

ASC checks the target kind, argument types, required constant values, inheritance, repeatability and conflicts for every active application. Keep `@` adjacent to the attribute name. Consecutive attributes attach to the same entity, including across [line breaks](statement-termination.md#a-grammatical-component-is-required). Applying a named descriptor checks its contents against the actual target.

| Attribute | Role | Applicable targets in the design | Inherits into nested scopes? |
| --- | --- | --- | --- |
| `@file` | File header | Source file | Its contents can inherit |
| `@arithmetic` | Semantics | File, declaration group, function, executable block | Yes |
| `@atomic_order`, atomic descriptors | [Order and scope fields](memory-ordering.md#lexical-atomic-contracts) | File, declaration group, function, executable block | Yes, field by field |
| `@seqcode` | [Statement and region boundaries](memory-ordering.md#compiler-ordering) | Executable block | Constrains the region |
| `@critical` | [Exclusion and cleanup](volatile-and-mmio.md#critical-sections) | Executable block | Guards the dynamic extent |
| `@requires_lock_free` | [Implementation requirement](../compiler/atomic-lowering.md#implementation-strategies) | Function | Check reachable operations |
| `@requires_progress` | [Proposed scheduling requirement](synchronization.md#three-levels-for-future-gpu-and-npu-lowering) | Kernel | Check at dispatch |
| `@optimize` | Hint | File, group, function, block | Yes |
| `@diagnostic` | Diagnostic policy | File, group, function, block | Yes |
| `@align(N)` | [Minimum storage alignment](alignment.md#object-alignment) | Addressable `let` or `var` object | No |
| `@shadow` | Binding | Individual local `let` or `var` | No |
| `@comptime` | [Required evaluation](compile-time-evaluation.md) | Function, block, conditional, switch or loop | All computations in its execution |
| `@if_enabled` | [Conditional compilation](compile-time-evaluation.md#selection-rules) | Structured statement or file-level declaration chain | Select one arm at most |
| `@range`, `@contract(range = …)` | [Value constraint](range-contracts.md) | Binding, field, parameter or result | No. Writes through aliases retain the storage obligation. |
| `@requires` | [Contract](compile-time-evaluation.md#contracts-and-configuration) | Callable or schedule | Applies to its use |
| `@label` | [Structured transfer](control-flow.md#structured-labels) | Loop or ordinary block | Names one enclosing target |
| `@dispatch_order`, `@tile` | [Proposed scheduling requests](../compiler/dispatch-order.md#schedule-requests) | Dispatch or its schedule | No. Check the requested level and shape. |
| `@unroll` | [Hint or requirement](../compiler/loop-expansion.md#unroll-forms) | Loop | No |
| `@intrinsic` | Declaration | Function | No |
| `@noescape`, `@borrows`, proposed `@leases` | [Escape and release contracts](escape.md#verified-summaries) | Function and named inputs | No |
| `@may_alias`, `@noalias` | [Access relationships](memory-domains.md#address-space-alias-matrix) | Function and named regions | No |
| `@verify` | [Proposed proof requirement](../compiler/memory-verification.md#verification-budgets) | Function | No |

The `@optimize`, diagnostic and intrinsic spellings are proposals. Further possibilities include `@vectorize` and optimization goals. [`static_assert`](compile-time-evaluation.md#static-assertions) is a separate built-in form. The parser recognizes the complete `@if_enabled` chain. An attribute descriptor cannot synthesize its syntax. An unknown or malformed semantic attribute must never be treated as an ignorable hint.

| Input | Expected response |
| --- | --- |
| `@unroll(factor = 4) var count = 0u32` | Wrong target. A variable is not a loop. |
| `@shadow { let x = 1i32 }` | Require one [eligible binding](scope-and-visibility.md#explicit-shadowing). |
| `@arithmetic(round = 1u32)` on a function | Expected a rounding mode. |
| `@arithmetic(round = nearest_even)` and `@arithmetic(round = toward_zero)` on one function | Duplicate field. Point to both assignments. |
| `@file(LATER)` with a later `define LATER` | Descriptor unavailable at the file header. |
| Attribute argument read from a runtime variable | Required compile-time evaluation failed. |
