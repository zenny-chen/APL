# Function types and signatures

[APL overview](../../README.md#language-design-notes) · [Type aliases](type-system.md#transparent-type-aliases) · [Closures](closures.md) · [Unit and never](unit-and-never.md)

**Design direction.** AL treats functions as values. A program can bind, pass, return and call a function using its type. A uniquely resolved name yields a function value. An [overloaded reference](overloading.md#function-references) requires a locally known target type. Parentheses after a value invoke it.

File-level named functions support [forward calls and mutual recursion](scope-and-visibility.md#forward-references). A complete signature can support ordinary call checking before body analysis. Required compile-time calls also need an available implementation.

## From declaration to call

Calls use positional arguments only. AL has no named arguments. ASIL retains declaration parameter names for documentation and IDE inlay hints. Renaming a parameter alone leaves positional calls intact. An [anonymous struct](structs.md#function-interfaces) can supply named fields inside **one** argument.

```text
fn funcA(x: i32, y: f32) -> bool {
    return x > 0i32 && y > 0.0f32
}

fn funcB(a: i32, b: f32) -> bool {
    return a < 0i32 && b < 0.0f32
}

let funcRef: fn(i32, f32) -> bool = funcA
let other = funcB
let accepted = funcRef(10i32, 0.5f32)
```

Both bindings have type `fn(i32, f32) -> bool`. The last line produces `true`. No address-of or dereference operator is needed. The compiler can infer the type of `other` because `funcB` resolves to one concrete function here.

| Concept | Example | What it tells a caller |
| --- | --- | --- |
| Source name | `funcA` | Which declaration to look up in scope |
| Declaration signature | `fn funcA(x: i32, y: f32) -> bool` | The declared name, any generic parameters, named inputs and result |
| Function type | `fn(i32, f32) -> bool` | Ordered parameter modes and types plus the result type |
| [Overload key](overloading.md) | `(S1, funcA, [i32, f32])` | Which declaration matches the name and ordered inputs in scope |
| Symbol identity | `F2101` | Which function an ASIL query addresses in a snapshot |
| Contract | Preconditions, effects and guarantees | Which calls are permitted and which assumptions a caller may use |
| Implementation | Algorithm and schedules | How the function computes its result on a particular target |

The two declarations share a call shape. Their parameter names, symbol identities and bodies can differ. The declaration signature includes the result. ASC selects an overload from its inputs, then checks the full type. A target can emit more than one physical entry for a single semantic function.

## Type grammar and compatibility

```ebnf
function_type   = "fn", "(", [ parameter_type, { ",", parameter_type } ], ")", "->", type ;
parameter_type  = [ borrow_mode ], type ;
named_parameter = identifier, ":", parameter_type ;
argument        = [ borrow_mode ], expression ;
borrow_mode     = "ref", [ "mut" ] ;
```

The fragment spells out the result even for a function returning [`unit`](unit-and-never.md#unit). AL uses one native call model. [Physical calling conventions](../compiler/calling-conventions.md) belong to target lowering. Assuming compatible domains and contracts, compare arity, each ordered pair of passing mode and canonical type, and the result after expanding transparent aliases. Use exact type matching in this initial model. The `argument` rule applies to ordinary positional calls. The `borrow_mode` tokens are mandatory when the selected parameter requires a borrow.

| Type | Meaning |
| --- | --- |
| `fn() -> unit` | No arguments, one possible normal result |
| `fn(unit) -> unit` | One argument of type `unit` |
| `fn(u32, u32) -> (u32, bool)` | Two arguments, one tuple result |
| `fn((u32, u32)) -> bool` | A single pair as input |
| `fn(fn(i32) -> bool, i32) -> bool` | A function and an integer as inputs |
| `fn(u32) -> never` | No normal return, even through an indirect call |

```text
let bad = funcRef(10u32, 0.5f32)    # Error. Expected i32 for argument 1, found u32.
```

The explicit suffix fixes the first argument's type. Its numerical value fitting in `i32` cannot change that type. A [diagnostic](../compiler/diagnostics.md) can point to the literal and suggest `10i32` if a signed literal was intended.

## Parameter modes

| Parameter | Argument | Obligation |
| --- | --- | --- |
| `x: T` | `x`, `move(x)` or an owned result | Supply a value. Copy if permitted or transfer ownership. |
| `x: ref T` | `ref x` | Borrow for shared observation. Compatible reads may coexist. |
| `x: ref mut T` | `ref mut x` | Borrow writable storage exclusively for the affected region. |

Spell a borrow on **both** sides, including calls through function values. An unmarked argument selects by-value passing. `move(x)` supplies a value and adds no fourth mode. There is no implicit borrowing, change of mode, array decay or fallback to another overload when a loan is invalid. In a signature, `ref` qualifies a parameter. It does not introduce a storable reference type. The same spelling appears in [lambda captures](closures.md#capture-lists), which have their own capture lifetimes.

```text
type Row = Array<i32, 4>

fn process(data: Row) -> unit { }
fn process(data: ref Row) -> unit { }
fn process(data: ref mut Row) -> unit { data[0] = 0i32 }

var row: Row = [1, 2, 3, 4]
process(row)
process(ref row)
let reset: fn(ref mut Row) -> unit = process
reset(ref mut row)                        # row[0] becomes zero
reset(ref row)                            # Error. Different mode.
process(ref mut [1i32, 2i32, 3i32, 4i32]) # Error. Immutable temporary.
```

Evaluate arguments once from left to right. Preserve earlier loans across later argument evaluation and the call as required. Reject overlapping incompatible borrows, including a later argument that would move an already borrowed owner. Non-escaping uses end when finished. [Returned and asynchronous loans](escape.md) can have obligations beyond the call. A [temporary](temporary-objects.md) can supply a value or a shared borrow with an adequate lifetime.

### Passing a view

A passing mode describes access to the parameter object. An access permission in a type describes what can be done through a view. Keep the two facts independent.

| Parameter | What the callee receives |
| --- | --- |
| `p: ptr<i32, read>` | A pointer value with read access to its region |
| `p: ref mut ptr<i32, read>` | Exclusive access to the pointer slot. It can install a compatible pointer of sufficient lifetime. The pointee stays read-only. |
| `p: ptr<i32, read_write>` | A pointer value carrying its existing writable loan. Passing it by value cannot duplicate exclusivity. |
| `src: ref Array<i32, 4>` | Shared access to the entire fixed array with its extent intact |

In a tensor interface, `a: ref tensor<f16, M, K>` borrows a tensor. A future `tensor<f16, M, K, read>` could encode a persistent view permission. The latter spelling is illustrative. If both appear, enforce both sets of constraints. For example, a `matmul_into` accepting two shared tensors and one exclusive initialized output would be called as `matmul_into(ref a, ref b, ref mut c)`.

## Higher-order functions

```text
type Predicate = fn(i32, f32) -> bool

fn choose(positive: bool) -> Predicate {
    if (positive) {
        return funcA
    }
    return funcB
}

fn test(p: Predicate, x: i32, y: f32) -> bool {
    return p(x, y)
}

let selected = choose(false)
let ok = test(selected, 10i32, 0.5f32)    # false
```

The same `Predicate` alias works in a parameter, a result and a local binding. A [noncapturing lambda](closures.md#plain-functions-and-capturing-lambdas) can supply the same type.

## Selecting a function at compile time

```text
define USE_PRODUCT = true
type BinaryOp = fn(i32, i32) -> i32

fn sum(a: i32, b: i32) -> i32 {
    return a + b
}

fn product(a: i32, b: i32) -> i32 {
    return a * b
}

@if_enabled(USE_PRODUCT) {
    fn selected(a: i32, b: i32) -> i32 { product(a, b) }
} else {
    fn selected(a: i32, b: i32) -> i32 { sum(a, b) }
}

fn compute(x: i32, y: i32) -> i32 {
    let op: BinaryOp = selected
    op(x, y)
}
```

Exactly one `selected` signature enters the enclosing file scope. `compute(6i32, 7i32)` yields 42 with the flag enabled and 13 otherwise. Both arguments can arrive at runtime. ASC may inline the selected function.

[Conditional compilation](compile-time-evaluation.md#file-scope-and-forward-calls) determines which implementation exists. An [`@comptime fn`](compile-time-evaluation.md#mandatory-function-evaluation) instead requires every call to finish during compilation. A runtime function value cannot defer that obligation. Parameter-level specialization remains open.

## ASIL and AIR

**Proposed ASIL view.** Intern the canonical type once per semantic snapshot. Retain the source alias for display and the function ID for navigation.

```text
T2048 = fn(i32, f32) -> bool
alias Predicate = T2048
F2101 = funcA(x, y) : T2048
F2102 = funcB(a, b) : T2048
V3072 = funcRef : T2048 = F2101
```

```text
semantic.get_type("T2048")
semantic.get_signature("F2101")
semantic.get_contract("F2101")
semantic.get_algorithm("F2101")
```

An editor can display the parameter names from the declaration when the target is known. An indirect caller with only `T2048` still knows each parameter mode and type and the result type. It cannot infer purity from that type. AIR should preserve the callee identity when known and record the call type and required guarantees otherwise. A target that cannot implement a remaining indirect call needs a lowering strategy or a diagnostic.

## Open decisions

- Specify how effects, nested view permissions, address spaces and device domains constrain higher-order compatibility. A higher-order call must preserve the callee's preconditions and the caller's required guarantees.
- Decide whether a missing result annotation abbreviates `-> unit`, and how generic built-ins become concrete function values.
