# Type system

[APL overview](../../README.md) · [Operators](operators.md) · [Definitions](definitions.md) · [Compile-time evaluation](compile-time-evaluation.md)

**Design direction.** AL uses strong static typing with local inference. A reader should be able to determine a built-in operation from its spelling and the static types of its operands. The compiler can publish that decision through ASIL even when the author omits a type annotation.

## Boolean type

**Design direction.** The built-in scalar type `bool` has exactly two values, `true` and `false`. A comparison produces a Boolean for scalar operands. Each [control-flow condition](control-flow.md) must have type `bool`. This rule also applies to contract predicates such as `requires group_size > 0u32`. An integer, pointer, tuple, or vector cannot implicitly supply a truth value.

```text
let x: i32 = 1
let b: bool = true
let present = x != 0

if (b) { consume(x) }
if (!b) { wait() }
if (present) { record(x) }
if (x) { }                  # Error. Expected bool, found i32.
```

The literals in this example use the surrounding `i32` context. A test for a positive count, a nonzero count, and a particular status bit express different intentions. ASC can diagnose an integer test without choosing a replacement for the author.

**Working proposal.** Disallow implicit conversion in the other direction as well. Under this rule `let n: u32 = true` and `b + 1u32` are errors. The explicit conversion `u32(b)` in the [group-count example](compile-time-evaluation.md#mandatory-function-evaluation) would produce zero or one. The conversion syntax and the in-memory representation of `bool` remain open.

### Masks and uniformity

A comparison of two vectors may produce a Boolean mask. Under the proposed vector model, `any(mask)` and `all(mask)` ask two different questions and both yield a scalar Boolean. A lane-wise `select(mask, a, b)` produces a vector. A mask cannot be used directly as an `if` test.

A scalar Boolean can vary across [SPMD invocations](spmd.md#divergence-and-synchronization), including GPU lanes. Its type alone gives no guarantee of uniform control flow. ASC must analyze the value's origin and the relevant [participation domain](bit-operations.md#reduction-domains) separately.

## Local inference

```text
let a: u8 = 250u8
let b = 10u8
let sum = a + b
let capped = add.saturate(a, b)
```

Under the working integer rules, both results have type `u8`. The first value is 4 and the second is 255. Inferring the result type does not widen the addition.

| Expression | Inferred type | Reason |
| --- | --- | --- |
| `10u8` | `u8` | Explicit suffix |
| `a + b` | `u8` | Identical operand types |
| `add.saturate(a, b)` | `u8` | Saturation changes the value policy, preserving the operand type |
| `a /> 1u32` | `u8` | A shift takes its result type from the left operand |
| `u32(a) + u32(b)` | `u32` | Both operands are widened before addition |

The order of conversion is observable. `u32(a + b)` widens the wrapped value 4. Widening both inputs before adding yields 260. The notation `u32(x)` illustrates a lossless conversion here.

### Numeric literals and calls

An explicit numeric suffix fixes the literal type. A direct named call assigns unsuffixed numeric literals their language defaults before [exact overload lookup](overloading.md#direct-calls-and-literals). The rule applies even if the name has only one declaration. An explicit initializer annotation can supply the literal type directly. This distinction keeps adding a new overload from changing the meaning of a previously accepted numeric call.

## Fixed-width integers

The [integer design](integer-types.md) defines signed and unsigned 8-, 16-, 32- and 64-bit integers, the distinct size types `isize` and `usize`, and target support for `Int<N>` and `UInt<N>`. The logical width controls arithmetic even when a register or memory slot has extra bits. A backend that carries a `u8` in a 32-bit register must preserve each observable eight-bit result.

Use [explicit conversions](conversions.md) to choose when to widen, how to handle overflow and whether to reinterpret bits. Integer-to-integer `T(x)` wraps to the destination width. A [scalar bitcast](conversions.md#scalar-bitcast) preserves the logical bits and requires equal widths.

### Mixed operands

Ordinary binary integer arithmetic requires matching operand types. A shift count has its own type rule. This keeps overload search and target-dependent integer promotion out of the examples.

```text
let x = 1i32
let y = 2u32
let z = x + y          # Error. The operand types differ.

let small = 7u8
let wide = 100u32
let total = u32(small) + wide
```

An error here should name the operand types and the operator. The compiler should avoid suggesting a narrowing conversion unless it can show that the conversion is valid under a specified policy.

## Types, bindings, and evaluation

These are separate questions. A value can have a known static type even when its bits will only be available at runtime.

| Form | Initializer | Reassignment | Usable as a required constant |
| --- | --- | --- | --- |
| `define` | Must be evaluated at the definition | No | Yes |
| `let` | May depend on runtime input | No | No under the initial proposal |
| `var` | May depend on runtime input | Yes | No under the initial proposal |

The table describes ordinary local bindings. [File-scope objects](scope-and-visibility.md#global-initialization) require a compile-time initializer even for `var`. This does not turn the object into a `define` constant. A `let` binding fixes the pointer value. [Its access mode](pointers.md#construction-and-access) determines whether a store through it is permitted. A compiler may fold a particular `let` without making its use in a constant-only position legal.

## Arrays and structs

[Fixed arrays](arrays.md) include the element type and extent in their identity. `Array<Array<i32, 0>, 16>` and `Array<i32, 16, 0>` denote the same type with sixteen empty rows. [Copyability](arrays.md#whole-array-values) follows the element at every extent. [Object alignment](alignment.md) has no effect on type identity.

[Named structs and classes](structs.md#named-declarations) use nominal identity. An [anonymous struct](structs.md#anonymous-signatures) has an ordered signature of member names and resolved types. A transparent alias preserves either kind of identity. For example, `type Size = struct { width: u32; height: u32 }` gives a structural type a convenient spelling.

## Resources and optional values

A [resource owner](ownership.md) manages storage. A [bounded pointer](pointers.md) borrows access. A raw pointer requires explicit unsafe access. The element type, access permissions and [address space](memory-domains.md) constrain each layer of a nested pointer.

[`T?`](optional.md) expands to `Optional<T>`. A missing value, a null raw pointer and an uninitialized slot are distinct. Wrapping a resource preserves its copying and lifetime constraints.

## Objects with constrained access

[`Atomic<T>`](atomic-operations.md) and [`Volatile<T>`](volatile-and-mmio.md) establish distinct requirements. Use [pointer access modes](access-modes.md) for a temporary view or the combined `ptr<T, atomic_volatile>`. Nested wrappers are rejected. A read-modify-write needs both read and write permission.

## Range and domain types

[`Range<T>`](ranges.md) is a first-class value over a supported integer type. A stride or reversal selects a traversal type. `RangeND<T, N>` binds the coordinate type and rank independently of the extents. The proposed aliases `Range2D<T>` and `Range3D<T>` preserve the corresponding rank-two and rank-three type identities. A traversal can yield more elements than fit in `T` or `usize`.

## Text types

[`char`](text.md#types-and-invariants) holds one Unicode scalar. `char8` and `char16` each hold one code unit. All three are distinct from integer types. The immutable types `str` and `str16` preserve their encoding across calls and overload resolution. Explicit transcoding changes the encoding. Rebinding a `var` does not mutate a string.

## Transparent type aliases

**Design direction.** A `type` declaration gives an existing type another source name. It preserves the underlying type's identity, layout and operations. No conversion is needed between an alias and its expansion.

```text
type Index = u32
type Coordinate = (i32, i32)
type Rectangle = (Coordinate, Coordinate)
type Color = (f32, f32, f32, f32)
type Vertex = (Coordinate, Color)
type Handler = fn(Vertex) -> unit
type RenderTask = (u64, (u32, u32, u32), (Rectangle, Color), Handler)

let origin: Coordinate = (0i32, 0i32)
let bounds: Rectangle = (origin, (640i32, 480i32))
let (top_left, bottom_right) = bounds
```

Here `top_left` has the same type as `(i32, i32)`. `Rectangle` retains two levels of grouping. It cannot bind to a flat four-element tuple. Given a `task: RenderTask`, successive [destructuring bindings](expressions.md#one-evaluation-two-bindings) recover its parts.

```text
let (task_id, dimensions, region, handler) = task
let (width, height, depth) = dimensions
let (rect, color) = region
handler((origin, color))
```

The last call passes one `Vertex` to a [function value](functions.md). Passing two arguments would change the call shape. ASIL should retain the source spelling for display alongside the canonical type used for equality checks.

### Generic aliases

**Proposal.** Substitute explicit type arguments before comparing the resulting types.

```text
type Pair<T> = (T, T)
type Triple<T> = (T, T, T)
type BinaryOp<T> = fn(T, T) -> T
type Task<T> = fn() -> T

type BoxCorners = Pair<Pair<i32>>
type ComputeTask = Task<f32>
type RenderCommand = Task<unit>
```

`BoxCorners` expands to the same type as `Rectangle`. `RenderCommand` expands to `fn() -> unit`. The two adjacent closing angles in `BoxCorners` follow [maximal munch](lexical-structure.md#maximal-munch). Recursive aliases and the exact generic parameter grammar remain open.

## Callable and result types

A [function type](functions.md#type-grammar-and-compatibility) describes a call. A [capturing lambda](closures.md) also carries an environment. The result type distinguishes [`unit` and `never`](unit-and-never.md). One admits a single value and the other admits none. The latter rules out normal return even when the caller only knows the function type.

## Floating-point types

An unconstrained floating literal has type `f32`. A direct annotation can select the format before the literal is rounded. [Floating-point types and conversions](floating-point.md) explains why `f16` and `bf16` require explicit conversion even though both occupy 16 bits. [Arithmetic contracts](arithmetic-contracts.md) specify rounding, subnormals, NaNs, signed zero, fusion and exceptions.

## Beyond scalar integers

The [matrix product in the README](../../README.md#al-source-language) uses [shared parameter modes](functions.md#passing-a-view) `ref tensor<f16,M,K>` and `ref tensor<f16,K,N>`. The two appearances of `K` impose an equality constraint. A type checker can diagnose a mismatch before choosing CPU vector instructions or a GPU tile size. The algorithm explicitly widens operands to `f32` and supplies its own arithmetic contract.

The integer rule for wrapping addition does not define floating-point addition. Tensor layouts, access qualifiers, and the distinction between shape parameters and runtime sizes require their own decisions.

## Open questions

- Should `i32` become the default for unsuffixed integer literals?
- How should the parser and type checker represent the minimum signed value, such as `-128i8`?
- Should the portable profile require 128-bit integers? Which scalar floating-point formats and aggregate types belong in that profile?
- Should right shift depend on signedness? See the [candidate operator mapping](operators.md#operator-mapping).
