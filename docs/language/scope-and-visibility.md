# Scope, visibility and initialization

[Functions](functions.md) · [Overloads](overloading.md) · [Definitions](definitions.md) · [Attributes](attributes.md) · [Compiler model](../compiler/semantic-analysis.md)

**Design direction.** Collect active file-level function signatures before checking ordinary calls. Resolve objects and compile-time bindings at their textual points of use. Knowing that a symbol exists does not grant access to its value.

## Forward references

| Entity or use | May refer to a later definition in the same file? |
| --- | --- |
| Ordinary call to a named file-level function | Yes, including mutual recursion |
| Overloaded call or typed function reference | Yes, with [exact resolution](overloading.md#direct-calls-and-literals) |
| Call to an [`@comptime fn`](compile-time-evaluation.md#mandatory-function-evaluation) | No. Even a runtime caller needs the implementation at the call site. |
| Required evaluation of a function call | No, the implementation and required dependencies must already be available |
| `define`, named attribute descriptor or module alias | No |
| File or local `let` and `var`, including lambda captures | No |

```text
fn is_even(n: u32) -> bool {
    if (n == 0u32) { return true }
    is_odd(n - 1u32)
}

fn is_odd(n: u32) -> bool {
    if (n == 0u32) { return false }
    is_even(n - 1u32)
}
```

Each definition supplies its own declaration. No separate local prototype is needed. The complete visible set of active function signatures participates in ordinary overload lookup. Reordering those definitions alone cannot change selection when their visibility, signatures and contracts are unchanged. An overloaded reference still needs a locally known function type. Signature-only fragments in examples illustrate interfaces.

A declaration group with [lexical attributes](attributes.md#a-file-and-its-declaration-groups) contributes to the same enclosing name scope. An active file-level [`@if_enabled` group](compile-time-evaluation.md#file-scope-and-forward-calls) contributes declarations to that same scope. Inactive groups contribute no candidates. Forward references do not make a later constant available to an earlier signature, function body or attribute. Import order across files, recursive type declarations, and interface-only declarations for foreign functions or intrinsics require their own rules.

## Point of binding

Resolve the initializer in the previous environment. Introduce the new binding only after checking the initializer and its type. The same rule applies to objects at file scope, function locals and eligible header bindings. A lambda cannot capture a later local.

```text
fn read_counter() -> u32 {
    counter                       # Error. No earlier visible counter.
}

var counter: u32 = 0u32
```

Moving the declaration above the function fixes the error. Calling `read_counter` only after initialization cannot change how the body binds the name.

## Global initialization

Every file-scope `let` and `var` initializer must be computable at its declaration. A variable can still change at runtime. A file-scope `let` remains an object even if the optimizer folds all reads. Only a designated constant binding such as `define` can supply its value directly where a constant is required.

```text
define N = 16u32

@comptime
fn calculate_size(n: u32) -> u32 {
    n * N
}

var buffer_size = calculate_size(N)   # 256u32
```

Moving `N` below the function makes the reference in `n * N` invalid, even if the call follows `N`. Moving the initializer above the function while keeping `N` first fails because a signature alone cannot evaluate the call. The forward-call exception applies to ordinary functions. Calling `calculate_size` from an ordinary body still requires compile-time evaluation.

The following cycle illustrates why textual visibility alone is insufficient.

```text
var a: i32 = get_b()
var b: i32 = a

fn get_b() -> i32 {
    b
}
```

The call can find a signature, and the function body can see `b`. Nevertheless `get_b()` is unavailable for required evaluation and reads mutable runtime state. The initializer of `b` also attempts to read a runtime object. Reject the program without inventing zero defaults or implicit startup code. A diagnostic may trace the dependency `a → get_b() → b → a`.

Dynamic setup belongs in an explicit function called by the program. Object storage, startup sequencing across modules and future dynamic initialization facilities remain separate design questions.

## Explicit shadowing

A binding can hide an eligible outer object only by declaring that intent. The exception for function parameters keeps ordinary parameter names independent of global object names.

| Situation | Without `@shadow` | With `@shadow` |
| --- | --- | --- |
| Parameter hides a global `let` or `var` | Allowed | Attribute inapplicable to parameters |
| Local hides a global object | Error | Allowed |
| Nested local hides an outer local or parameter | Error | Allowed |
| Duplicate in the same name scope | Error | Error |
| Hides a visible `define` constant, descriptor or module alias | Error, including parameters | Error |
| Uses a reserved keyword or built-in type name | Error | Error |
| No matching outer binding | Ordinary declaration | Error |

```text
fn consume_value(a: i32) -> i32 {
    let result = {
        @shadow let a = a
        a + 1i32
    }
    result + a
}
```

In `@shadow let a = a`, the initializer reads the parameter. The addition inside the block reads a new local. The final addition reads the parameter again. With input 3 the result is 7. A compiler can give these bindings distinct IDs even if both use the same physical register.

```text
fn square(x: f16) -> f32 {
    let product = {
        @shadow let x = x.widen<f32>()
        x * x
    }
    product
}
```

The inner type may differ. `@shadow` affects name lookup only. Copying, moving and borrowing follow the initializer and the type's ownership rules. The attribute applies to one binding, never to an entire block. Removing the outer binding makes a remaining `@shadow` a diagnostic, which helps catch stale intent after refactoring.

```text
define MAX_SIZE = 256u32
fn invalid() -> unit {
    @shadow let MAX_SIZE = 128u32   # Error even with explicit intent
}
```

The exact grammar for annotating destructuring patterns or condition headers remains open. Ordinary name protections apply wherever a binding can be introduced.

## Module qualification and aliases

```text
module graphics.renderer

define curr_renderer = graphics.renderer
var counter: u32 = 0u32

fn process(counter: u32) -> unit {
    curr_renderer.counter = graphics.renderer.counter + counter
}
```

Both qualified expressions denote the same module object. The bare `counter` refers to the parameter. A call with 5 followed by a call with 3 leaves the initially zero object at 8. No `global` keyword or relative `outer.outer` path is necessary.

A module alias binds an already visible module identity at compile time. The current module is available after its header. Other modules must first be made visible by import. Resolve the member at the use site, with the original access checks, target and declaration order. Binding an alias cannot expose private members or let an earlier function read a later object.

```text
module graphics.client
import graphics.renderer
define renderer = graphics.renderer
```

The alias introduces no new module instance, runtime storage or textual expansion. It cannot be reassigned or shadowed. `define renderer: module = graphics.renderer` is a candidate explicit annotation. In contrast, `#define renderer = graphics.renderer` is a [line comment](comments.md). For naming by semantic role, see [Astra Language Coding Conventions](../coding-conventions.md).
