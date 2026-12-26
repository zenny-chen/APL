# Function overloading

[Function types and signatures](functions.md) · [Type system](type-system.md) · [Calling conventions and ABI](../compiler/calling-conventions.md)

**Design direction.** AL resolves ordinary overloads at compile time by exact lookup. A caller supplies a name and an ordered list of argument modes and types. The selected declaration supplies the result type. ASC searches the [complete active function set](scope-and-visibility.md#forward-references) for the scope. It uses no implicit conversion, candidate ranking or inference from later uses of a result.

[`T?`](optional.md#construction-and-absence) and `Optional<T>` share one overload key. T and `Optional<T>` remain distinct. A call cannot implicitly wrap a payload or select an overload to infer the missing type of bare `none`.

## What distinguishes declarations

Consider a declaration in scope `S1`.

```text
fn process(x: i32, y: f32) -> bool {
    return x > 0i32 && y > 0.0f32
}
```

| View | Example | Purpose |
| --- | --- | --- |
| Declaration signature | `fn process(x: i32, y: f32) -> bool` | Describe the source interface to readers and ASIL clients |
| Function type | `fn(i32, f32) -> bool` | Check a function value against a complete expected type |
| Overload key | `(S1, process, [i32, f32])` | Select one declaration in the resolved scope |
| Function identity | `F3104` | Refer to the selected declaration across semantic queries |

Each entry in the key pairs the [passing mode](functions.md#parameter-modes) with the canonical type. An unmarked input stands for value mode. The ordered list determines arity. It excludes parameter names, the function's own return type, physical calling conventions and schedules. Expand [transparent aliases](type-system.md#transparent-type-aliases) recursively before comparison. Preserve tuple boundaries and complete function parameter types.

Each row describes an independent pair of declarations in the same scope. Assume `type Index = u32`.

| First | Second | Outcome |
| --- | --- | --- |
| `f(i32)` | `f(u32)` | Distinct signedness |
| `f(i32)` | `f(ref i32)` | Distinct passing modes |
| `f(ref i32)` | `f(ref mut i32)` | Shared versus exclusive |
| `f(ref Array<i32, 2, 3>)` | `f(ref Array<Array<i32, 3>, 2>)` | Duplicate after shape normalization |
| `f(fn(ref i32) -> unit)` | `f(fn(i32) -> unit)` | Distinct callback types |
| `f(i32)` | `f(i32, f32)` | Distinct arity |
| `f(i32, f32)` | `f(f32, i32)` | Distinct order |
| `f((i32, f32))` | `f(i32, f32)` | One pair versus two arguments |
| `f(struct { x: i32; y: i32 })` | `f(struct { y: i32; x: i32 })` | Distinct [ordered signatures](structs.md#anonymous-signatures) |
| `from_indexed(E, T)` | `from_indexed(struct { entries: E; fill: T })` | Two [call shapes](arrays.md#two-call-shapes) for entry array type E and element type T |
| `run()` | `run(unit)` | Distinct even if both use zero physical argument bytes |
| `f(x: i32)` | `f(y: i32)` | Duplicate key |
| `load(Index)` | `load(u32)` | Duplicate after alias expansion |
| `read() -> i32` | `read() -> f32` | Duplicate even with an annotated caller |
| `run() -> unit` | `run() -> never` | Duplicate even with different control flow |

Reject duplicate definitions at declaration time. The first design excludes mixing generic and ordinary functions of the same name in a scope. Generic instantiation is a separate operation. Different target schedules for one algorithm share its semantic identity. [User-defined operator overloading](operators.md) remains excluded.

## Direct calls and literals

```text
fn process(x: i32) -> unit
fn process(x: f32) -> unit

process(10i32)       # Select process(i32)
process(0.5)         # Defaults to f32
process(0.5f32)      # Select process(f32)
process(0.5f64)      # Error. No implicit narrowing.
process(10u32)       # Error. No exact match.
process(10i16)       # Error. No implicit widening.
```

The first two lines show signatures only. For a named direct call, determine each numeric argument's type before lookup. An explicit suffix fixes the type. An unsuffixed integer or floating literal uses its language default in this context, even with just one declaration. A literal outside the chosen type's range needs a diagnostic. Never retry it against successive candidates.

[Size suffixes](integer-types.md#size-types-and-identity) also fix the argument type. A function accepting `u64` cannot accept `1usz` implicitly, even on a target with 64-bit indices.

The default [floating literal](floating-point.md#literals-and-inference) type is `f32`. Adding `process(f64)` leaves `process(0.5)` unchanged. The proposed integer default `i32` would make `process(10)` select the integer overload. An explicit initializer such as `let count: u64 = 10` can give the literal its type directly, subject to range checking. An already typed `10i32` keeps its type.

## Function references

An overloaded name used as a value requires one locally known target function type. An unambiguous name still supports `let f = funcA`. If adding an overload makes a bare name ambiguous, report the ambiguity at the binding.

```text
fn calculate(x: i32) -> i32
fn calculate(x: f32) -> f32

type IntOp = fn(i32) -> i32
let a: IntOp = calculate
let b: fn(f32) -> f32 = calculate
let c: fn(i32) -> bool = calculate    # Error. Result type mismatch.

let d = calculate                     # Error here. No target type.
let result = d(10i32)                 # Cannot resolve d retroactively.
```

ASC resolves `c` in two steps.

1. Look up `calculate(i32)` using only the target's ordered parameter modes and types. This succeeds.
2. Check the full selected type `fn(i32) -> i32` against `fn(i32) -> bool`. Diagnose the incompatible result. Do not restart lookup.

An expected result at a direct call site follows the same order. `let flag: bool = calculate(10i32)` selects the integer function and then fails the binding check.

### Higher-order arguments

```text
type BinaryOp = fn(i32, i32) -> i32

fn sum(a: i32, b: i32) -> i32
fn sum(a: f32, b: f32) -> f32

fn apply(op: BinaryOp, a: i32, b: i32) -> i32 {
    return op(a, b)
}

let total = apply(sum, 10i32, 20i32)
```

The unique declaration of `apply` supplies the complete expected type for `sum`. ASC looks up `sum(i32, i32)` and verifies its result. The rule permits this local use of a declared type without asking two overload sets to resolve each other.

```text
fn dispatch(op: fn(i32) -> i32) -> unit
fn dispatch(op: fn(f32) -> f32) -> unit

dispatch(calculate)       # Error. Both names are overloaded.
let op: IntOp = calculate
dispatch(op)              # Exact match.
```

Do not try permutations of unresolved overload sets. A diagnostic can list their signatures and suggest an annotated binding.

### A callback result is part of the parameter

```text
fn register_callback(cb: fn(i32) -> bool) -> unit
fn register_callback(cb: fn(i32) -> u32) -> unit
```

These outer functions have distinct keys. Their single parameter types differ because each callback type retains its own result. Only the **outer** return type is excluded from the outer key.

## ASC lookup and ASIL queries

**Implementation proposal.** Resolve scope and name visibility first. Intern each canonical type and then the ordered list of `(Mode, TypeID)` pairs. Index declarations by `(ScopeID, NameID, ParameterListID)`. The list distinguishes zero parameters from one `unit` parameter. Compare complete keys on hash collisions. Constructing a list visits each parameter. An interned key allows an expected constant-time hash lookup.

Within a known scope and semantic revision an editor could ask for either the candidates or one resolved call.

```text
semantic.get_overloads("process")
semantic.resolve_function("process", ["i32", "f32"])
semantic.get_signature("F3104")
```

```json
{
  "id": "F3104",
  "scope": "S1",
  "name": "process",
  "parameters": [{"name": "x", "mode": "value", "type": "i32"}, {"name": "y", "mode": "value", "type": "f32"}],
  "result": "bool",
  "resolution": "exact"
}
```

In the separate [Row example](functions.md#parameter-modes), `semantic.resolve_function("process", ["ref mut Array<i32, 4>"])` picks the exclusive overload. A mode change invalidates both overload lookup and the selected function type, even if the machine ABI passes a pointer in either case.

An IDE can reuse a resolved call's function ID within that snapshot. Track the overload set for unannotated references and the full selected signature for callers. A changed result can invalidate a caller even though the overload key stayed the same. ABI lowering must preserve the selected identity.
