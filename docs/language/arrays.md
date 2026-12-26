# Fixed arrays, initialization and access

[Type system](type-system.md) · [Ownership](ownership.md) · [Ranges](ranges.md) · [Structs](structs.md) · [Initialization cases](../../experiments/README.md#array-initialization-and-struct-identity) · [Access cases](../../experiments/README.md#array-access)

**Design direction.** `Array<T, N>` owns exactly N elements of type T. The element type and the compile-time `usize` extent both participate in type identity. Check the extent for representability on the compilation target. In `Array<i32, 256>` the extent position supplies the `usize` context. `count()` returns N as `usize`. Use `Buffer<T>` for a dynamically sized allocation. An array retains its type at a call boundary. Borrow its elements explicitly when a [pointer](pointers.md) or slice is required.

> An array is a value whose type preserves its shape and whose ownership follows its elements.

See [whole values](#whole-array-values), [equality](#equality), [parameter passing](#passing-arrays), [multiple dimensions](#shape-and-indexing), [slices](#borrowing-a-slice) and [storage layout](alignment.md#fixed-array-layout).

## Literals and extents

```text
let inferred = [1i32, 2i32, 3i32, 4i32]
let annotated: Array<i32, 4> = [1, 2, 3, 4]
let empty: Array<i32, 0> = []

let short: Array<i32, 4> = [1, 2]       # Error. Two elements missing.
let mixed = [1i32, 2u32]                 # Error. Different element types.
let unknown = []                         # Error. No element type.
```

An array literal evaluates its elements once in source order. Infer the length from the number of entries and one common element type under the [literal rules](type-system.md#numeric-literals-and-calls). An explicit array annotation supplies the element context and requires an exact length. AL never supplies an implicit zero or promotes a typed element to reconcile a mismatch. Use [explicit filling](#prefix-and-indexed-initialization) for a shorter prefix.

### Empty arrays and nesting

An empty array still has a type and a value. Check the eligibility of T even when N is zero. Reject `Array<unit, N>` and `Array<never, N>` for every N under the [element stride rules](pointers.md#construction-and-access). An empty array of eligible elements can itself be an element, a parameter or a result.

```text
let row: Array<i32, 0> = []
let rows = Array<Array<i32, 0>, 16>.repeat(row)

rows.count()                 # 16usz
rows.is_empty()              # false
rows[15usz].count()          # 0usz
rows[15usz].is_empty()       # true
rows[16usz]                  # Error. Outer index out of bounds.
rows[0usz][0usz]             # Error. No inner element.

foreach item in rows { visit(item) }
```

For this example, `row` is copyable. A complete [traversal](control-flow.md) calls `visit` sixteen times. Traversing one row calls it zero times. The same distinction applies to strings. `Array<str, 0>` holds no strings, while `[""]` holds one empty string.

A borrow of the outer elements spans sixteen array objects. A row exposes zero `i32` elements. Its valid empty interval is `0usz..<0usz`. A bounded element cursor for that interval has `elembnd()` equal to `(0sz, 0sz)`. It permits no load or store. In particular, `row.as_ptr().load()` can never read an integer.

**Layout boundary.** Element count, logical payload and storage size are distinct. An addressable empty row used as an element must support the positive stride required by typed pointer operations. No padding or reserved storage adds a logical element. The target can eliminate unobservable storage while preserving identity, bounds and effects. An empty fixed array reserves one [alignment unit](alignment.md#fixed-array-layout) when materialized. An empty view's physical representation remains open.

## Repetition and ownership

```text
let zeros = Array<i32, 1024>.repeat(0i32)
let ids = Array<u32, 4>.repeat(next_id())
let none_used = Array<u32, 0>.repeat(next_id())
```

`repeat(value)` takes an ordinary value argument. Evaluate it once, including at length zero. If `next_id()` returns successive `u32` values starting at one, `ids` contains four ones and the second call consumes ID 2. AL has no `[value; count]` production.

For each source value let K be the number of destinations that receive it. Apply this rule **independently** to the repeated value, the fill value and each range entry.

| K | Requirement |
| --- | --- |
| 0 | Evaluate once. Release the unused owned value under normal lifetime rules. |
| 1 | A move into the sole slot is sufficient. |
| Greater than 1 | Require a copyable value. Never insert an implicit `clone()`. |

A move-only value cannot supply multiple slots. Where the count depends on runtime inputs, ASC needs evidence that at most one destination can use such a value. Use a generator to construct independent resources.

## Generation

```text
define SQUARES = Array<usize, 16>.generate(
    fn(i: usize) -> usize { i * i }
)

let ids = Array<u32, 4>.generate(
    fn(i: usize) -> u32 { next_id() }
)
```

1. Evaluate the callable expression and establish its [captures](closures.md) once, including for an empty array.
2. Pass a `usize` index and require a result of type T. Invoke the generator once per element in ascending order from `0usz` through the last valid index. There are no invocations at N = 0.
3. If the generator fails, stop. Release each successfully initialized element exactly once and never destroy an uninitialized slot. No partially initialized array escapes as a successful result. The general unwinding mechanism remains open.
4. Preserve observable call order, effects and failure behavior when unrolling, vectorizing or parallelizing the computation.

Starting at ID 1, this generator yields `[1u32, 2u32, 3u32, 4u32]`. It can also produce a distinct move-only owner at each index. The square table ends in `225usz`. Every initialization form can participate in [compile-time evaluation](compile-time-evaluation.md) when all required operations qualify. A constant extent alone cannot make a runtime effect legal in a `define`.

A nested generator can use an explicit capture to build a two-dimensional lookup table. The inner call for row 3 produces 48 through 63.

```text
define LUT = Array<Array<usize, 16>, 16>.generate(
    fn(y: usize) -> Array<usize, 16> {
        Array<usize, 16>.generate(
            fn[copy y](x: usize) -> usize { y * 16usz + x }
        )
    }
)
```

## Prefix and indexed initialization

```text
let prefix = Array<i32, 8>.fill_remaining([1i32, 2i32, 3i32], 0i32)
let selected = Array<i32, 8>.from_indexed(
    [(5usz, 200i32), (2usz, 100i32)],
    0i32
)
```

| Constructor | Result |
| --- | --- |
| `prefix` | `[1, 2, 3, 0, 0, 0, 0, 0]` |
| `selected` | `[0, 0, 100, 0, 0, 200, 0, 0]` |

`fill_remaining(prefix, fill)` accepts a prefix of type `Array<T, M>`. Reject M > N at compile time. Place its elements in slots zero through M − 1, then use `fill` for the remaining N − M slots. An empty prefix gives the result of `repeat(fill)`. A complete prefix still evaluates `fill` once.

`from_indexed(entries, fill)` accepts `Array<(usize, T), M>`. The result is a fully initialized, dense `Array<T, N>`. The indices may appear in any order. Each must be in `0usz..<N` and occur only once. Each explicit value supplies one slot. All other slots receive `fill`. The `usize` requirement belongs to this constructor. [Ordinary subscripts](#index-values) accept a wider set of integer types.

### Two call shapes

```text
let a = Array<i32, 8>.from_indexed([(2usz, 100i32), (5usz, 200i32)], 0i32)

let b = Array<i32, 8>.from_indexed(
    struct {
        entries = [(2usz, 100i32), (5usz, 200i32)],
        fill = 0i32
    }
)
```

These are two [overloads](overloading.md). The first receives two positional arguments. The second receives one [anonymous struct](structs.md#anonymous-signatures) with ordered signature `struct { entries: Array<(usize, T), M>; fill: T }` for the corresponding T and M. Both produce the same elements. Reversing the two members changes the argument type. A call of the form `from_indexed(entries = xs, fill = v)` is invalid. AL has no named arguments.

## Range initialization

`from_ranges(entries, fill)` takes pairs of `Range<usize>` and T, followed by a fill value. Use the [range membership rules](ranges.md#integer-ranges) for half-open and closed intervals. Every selected index must be in bounds. Reject any overlap between selected sets. A valid empty interval selects nothing, and `i..=i` selects just i. A single list can mix intervals and isolated indices.

```text
define OPCODES = Array<u32, 256>.from_ranges(
    [
        (0x00usz..=0x1Fusz, 1u32),
        (0x20usz..<0x40usz, 2u32),
        (0xFFusz..=0xFFusz, 3u32)
    ],
    0u32
)
```

The last entry assigns slot 255. No source-level successor of a closed upper endpoint is required. Check bounds and cardinalities without wrapping.

### Evaluation and validation

Evaluate entry expressions once in written order, including the bounds and value of each range, then evaluate the fill expression once. This also applies to empty intervals and complete coverage. The **placement** of the results follows the specified indices. Sorting the source expressions by destination could change their effects.

```text
let values = Array<i32, 16>.from_ranges(
    [
        (0usz..<4usz, next_id()),
        (8usz..<12usz, next_id())
    ],
    next_id()
)
```

Here assume a fresh `next_id() -> i32` starting at 1. Three calls produce the following array.

```text
[1, 1, 1, 1, 3, 3, 3, 3, 2, 2, 2, 2, 3, 3, 3, 3]
```

Diagnose statically known violations at compile time. Preserve checks for runtime-dependent bounds, duplicate indices and overlap before any invalid access or successful publication. A later entry cannot silently replace an earlier one. Report both conflicting entries when available. Optimization and optional diagnostics cannot weaken these obligations.

| Example for N = 8 | Outcome |
| --- | --- |
| Indices `5usz` then `2usz` | Valid, evaluate in that order |
| Indices `2usz` and `2usz` | Duplicate, even for equal values |
| Index `8usz` or interval `7usz..=8usz` | Out of bounds |
| `0usz..<4usz` and `4usz..=7usz` | Adjacent, fill evaluated once and unused |
| `0usz..=4usz` and `4usz..<8usz` | Overlap at 4 |
| `8usz..<8usz` | Empty, entry value evaluated once and unused |

## Index values

[Programming Guide](../programming_guide/array-indexing.md) · [Compiler Reference Manual](../reference_manual/array-indexing.md)

An ordinary subscript accepts any supported signed or unsigned [integer type](integer-types.md), including size types and supported extended widths. The same value rules apply to `get`, `get_mut` and `replace`. Reject `bool`, floating-point values, characters and code units. Accepting different index types introduces no implicit conversion between ordinary numeric operands.

> Array bounds shall be checked against the mathematical value of the fully evaluated index expression, after all source-level arithmetic and explicit conversions, but before any potentially lossy conversion introduced by the compiler for address calculation.

Evaluate the index once. For a resulting integer i the test is `0 <= i < N` in mathematical integers. Negative indices never count from the end. A [pointer offset](pointers.md#position-and-bounds) can be negative within its own bounds. N = 0 admits no index. An ill-typed expression or an unrepresentable literal is an error even for an optional lookup.

Assume `data: Array<i32, 256>`. The examples distinguish the width of the expression from the width of the target address.

| Expression | Evaluated index | Outcome |
| --- | ---: | --- |
| `data[255u8 + 1u8]` | 0 | Read slot 0 under the default wrapping addition |
| `data[u16(255u8) + 1u16]` | 256 | Compile-time bounds error |
| `data[4294967297u64]` | 4294967297 | Bounds error even on a 32-bit target |
| `data[u32(4294967297u64)]` | 1 | Read slot 1 after explicit conversion |
| `data[-1i32]` | −1 | Compile-time bounds error |
| `data.get(-1i32)` | −1 | `none` |
| `data.get(256u8)` | No value | Literal error before lookup |

Diagnose statically invalid direct accesses. Retain a checked failure path when validity depends on runtime data, unless a proof discharges the obligation. An optional lookup handles an out-of-range integer by returning `none`, with no element access. The [truncation advisory](../compiler/diagnostics.md#integer-truncation-in-array-indices) is independent of that decision.

## Element access

[Programming Guide](../programming_guide/array-borrows.md) · [Compiler Reference Manual](../reference_manual/array-borrows.md)

The pointer types below abbreviate the relevant address space, loan and storage constraints. A mutable borrow or replacement requires a writable array and freedom from conflicting live loans. Read access must also respect existing loans.

| Operation | Result on success | Bounds and failure |
| --- | --- | --- |
| `data[i]` as a value | `T`, requires a copyable element | Checked access to one slot |
| `data.get(i)` | `ptr<T, read>?` | One slot or `none` |
| `data.get_mut(i)` | `ptr<T, read_write>?` | One slot or `none` |
| `data.first()` / `data.last()` | `ptr<T, read>?` | First or last slot, `none` when empty |
| `data.first_mut()` / `data.last_mut()` | `ptr<T, read_write>?` | First or last slot, `none` when empty |
| `data.as_ptr()` | `ptr<T, read>` | Whole element region, possibly empty |
| `data.as_mut_ptr()` | `ptr<T, read_write>` | Whole element region, possibly empty |
| `data.replace(i, value)` | Previous `T` | Checked replacement of one slot |

A successful single-element borrow starts at that element and has relative `elembnd()` of `(0sz, 1sz)`. Its byte interval spans one element stride. This applies to both ends and both access modes. A whole-array borrow starts at element zero with relative bounds [0, N), subject to target span representability. The empty view has an end cursor and permits no dereference.

### Same location, different bounds

```text
let data = Array<i32, 256>.repeat(0i32)
let p = data.get(5u8).value()
let q = data.as_ptr().offset(5sz)

p.same_storage(q)     # true
p.same_location(q)    # true
p.overlaps(q)         # true

p.elembnd()           # (0sz, 1sz)
q.elembnd()           # (-5sz, 251sz)
p.offset(1sz)         # Legal one-past cursor
p.offset(1sz).load()  # Error. Outside the one-element loan.
q.offset(1sz).load()  # Read element 6
```

An optimizer can share the physical address calculation. Equal addresses alone never justify sharing [access permissions or bounds proofs](../compiler/memory-verification.md#optimization-and-evidence).

## Ownership of slots

> Every element of a fully constructed Array shall remain initialized throughout its observable lifetime.

A by-value read of a noncopyable T fails type checking. Use `get` or `get_mut` to borrow it explicitly. Reject `move(data[i])` when it would leave a hole. The same obligation follows every derived pointer, cast and reborrow. A `take()` that leaves an ordinary slot uninitialized is invalid even through a writable pointer.

```text
var buffers = Array<Buffer<u8>, 8>.generate(
    fn(i: usize) -> Buffer<u8> { Buffer<u8>(1024usz) }
)
let incoming = Buffer<u8>(512usz)
let old_buffer = buffers.replace(2u8, move(incoming))
```

The caller owns the previous buffer and slot 2 owns the incoming one. A failed bounds check cannot remove the old element. The operation gives no concurrent atomicity guarantee. See [ownership and initialization](ownership.md#allocation-access-and-initialization) for resource cleanup, including during construction.

| Element type | What remains initialized |
| --- | --- |
| `T` | Each slot holds a valid T |
| `Optional<T>` | Each slot holds `some` or `none`. [Optional take](optional.md#ownership-of-the-payload) leaves `none`. |
| `Uninit<T>` | Each slot holds the wrapper. Access to its inner T requires separate initialization evidence. |

### Mutable and resizable storage

`var` permits updates to a fixed array. Its length remains part of the type. A variable-length container can instead distinguish logical length from reserved capacity. A new empty container and one with 1,024 reserved slots can both have zero live elements. By comparison, `Array<Optional<T>, 16>` with all slots set to `none` still contains sixteen live optionals.

**Future design.** `DynamicArray<T>`, `push`, `pop` and `clear` are sketches for a resizable container. The relationship to `Buffer<T>`, capacity retention, growth and invalidation rules remain open. `Array<T, 0>` stays a fixed array.

## Whole-array values

Expand transparent aliases and [multidimensional shorthand](#shape-and-indexing) before comparing types. Whole-array assignment requires identical element types and extents at every level. Equal element counts or byte sizes alone are insufficient. Converting elements or reshaping requires an explicit operation.

For every valid extent, `Copyable(Array<T, N>) = Copyable(T)`. Apply the rule recursively, including at zero. `Array<i32, 0>` is copyable and `Array<Buffer<i32>, 0>` is move-only. Generic code can decide this from the element type without specializing on emptiness.

```text
let source = [1i32, 2i32]
var dest = source
dest[0] = 9i32                 # source[0] is still 1
dest = source                  # Both hold [1, 2] again
dest = [1u32, 2u32]            # Error. Different element type.
dest = [1i32]                  # Error. Different extent.
```

A value copy gives each array its own slots. Copying a shared pointer element preserves its target, bounds, permissions and lifetime. It does not duplicate the target. An explicit `clone()` requests elementwise cloning when T supports it. Assignment never inserts a clone.

```text
let source = [Buffer<i32>(8usz), Buffer<i32>(16usz)]
let bad = source               # Error. A buffer owns its allocation.
let independent = source.clone()
var dest = move(source)
dest = move(independent)
dest = move(dest)              # Error. Self-move.
```

For whole replacement, require a writable destination, valid input and compatible loans. Prepare the incoming value before retiring the previous contents. Release the old owned contents exactly once and transfer responsibility for the new contents. A copyable self-assignment preserves the value. Reject a known self-move and any move that would invalidate an outstanding loan. A moved source remains unavailable until valid reinitialization. An owned temporary can initialize its final destination directly.

**Value semantics do not mandate physical copying.** ASC can eliminate or propagate copies, reuse storage, replace aggregates with scalars, fuse loops or materialize only observed elements. Preserve all observable identities, evaluations, failures, effects, moves and destruction. The [compiler manual](../reference_manual/array-values.md) gives legality tests.

### Consuming traversal

```text
let buffers = [Buffer<u8>(8usz), Buffer<u8>(16usz)]
foreach move item in buffers {
    submit_owned(move(item))
    break
}
# buffers is unavailable. The traversal released the second buffer.
```

Assume `submit_owned` takes ownership. [Move traversal](control-flow.md#collection-traversal) consumes the entire source at entry, even for an empty array or an immediate exit. It owns the unvisited suffix and hands each element to the iteration binding once. There is no observable partially moved array. An ordinary indexed move remains illegal.

On iteration exit, run applicable [cleanups](defer.md#cleanup-order), including destruction of the current element if still owned. A local `continue` advances. Exhaustion, `break`, `return` or a labeled transfer leaving the traversal also releases every unvisited element exactly once. A sequential implementation can track the next index and current binding without a per-slot bitmap.

## Equality

Built-in `==` and `!=` require the same normalized array type and a defined element equality yielding scalar `bool`, even when N is zero. Borrow both operands for reading. A comparable move-only element requires no copy. For `a` and `b` of type `Array<T, N>` the element comparison defines the result.

$$
\operatorname{eq}_{\mathrm{Array}(T,N)}(a,b)
\quad\Longleftrightarrow\quad
\bigwedge_{0 \le i < N} \operatorname{eq}_T(a_i,b_i).
$$

Compare in increasing index order and stop at the first mismatch. Recurse on rows. Two eligible empty arrays compare equal without an element access. `!=` negates that result. A shape mismatch is a type error. Ordering operators are unavailable. A lexicographic comparison belongs in an explicit library algorithm.

- Follow the element's [arithmetic contract](arithmetic-contracts.md). Under strict floating equality, `[0.0f32] == [-0.0f32]` is true and an array containing a quiet NaN compares unequal even to itself. Preserve observable exceptions and short-circuiting.
- For the pointers [p and q above](#same-location-different-bounds), `[p] == [q]` is true. Only q authorizes a load at displacement one. Equal values need not be interchangeable in other operations.
- A byte comparison or vector reduction requires proof of equivalence, including padding, pointer identity and the effects of skipped comparisons. Preserve typed equality in ASIL and AIR until that proof is available.

## Passing arrays

Use the [parameter mode](functions.md#parameter-modes) at both ends of a call. For `type Row = Array<i32, 4>` these are distinct overloads.

| Declaration | Example call | Effect |
| --- | --- | --- |
| `fn process(data: Row) -> unit` | `process(row)` | Independent value for copyable Row |
| `fn process(data: ref Row) -> unit` | `process(ref row)` | Shared access to the caller's row |
| `fn process(data: ref mut Row) -> unit` | `process(ref mut row)` | Exclusive update of a writable row |

Transfer a named move-only value explicitly with `move(x)`. No array implicitly decays to an element pointer, slice or differently shaped value. `process([1, 2, 3, 4])` selects the value overload under the proposed `i32` default. `process(ref [1, 2, 3, 4])` borrows a [temporary](temporary-objects.md). An indirect ABI for a large array leaves these choices intact.

## Shape and indexing

`Array<T, M, N>` abbreviates `Array<Array<T, N>, M>`. Apply the rule recursively from the innermost extent outwards. Axis zero is outermost. Aliases for rows retain their dimensions. Two spellings of one type cannot define distinct overloads.

```text
type Row = Array<i32, 3>
let grid: Array<Row, 2> = [[1, 2, 3], [4, 5, 6]]
let same: Array<i32, 2, 3> = grid

grid[1, 0]                 # 4, equivalent to grid[1][0]
grid[0, 3]                 # Error on axis 1, even though 0 * 3 + 3 == 3
grid[1]                    # One Row
```

A comma separates indices. `a[i, j]` has the semantics of `a[i][j]`, including place selection for a write. Evaluate the base once, then evaluate and check each index once, left to right. A failed axis prevents later index effects. Selecting an intermediate row for further indexing requires no by-value read or copy. Apply [index rules](#index-values) at each step before any lossy compiler conversion. Reject excess indices.

> A valid linear address does not imply a valid multidimensional index.

| Query | `grid` | `rows` from the empty-row example |
| --- | --- | --- |
| `rank()` | `2usz` | `2usz` |
| `shape()` | `(2usz, 3usz)` | `(16usz, 0usz)` |
| `extent(0usz)` or `count()` | `2usz` | `16usz` |
| `extent(1usz)` | `3usz` | `0usz` |
| `scalar_count()` | `6usz` | `0usz` |

Shape lists extents in declared order. These facts are static for a fixed type. Check the axis against rank. Count leaves at the first non-array type, even if it is a struct. A zero extent makes the leaf count zero. Compute products mathematically and require representable `usize` results. The spelling of a singleton shape follows the future [singleton tuple decision](expressions.md). See [row-major layout](alignment.md#fixed-array-layout) for strides.

## Borrowing a slice

```text
let data = Array<i32, 256>.repeat(0i32)
let all = data.as_slice()          # Slice<i32>, 256 elements
let part = data[100usz..<200usz]   # Slice<i32>, 100 elements
let first = part[0]                # data[100]
let end = data[256usz..<256usz]    # Empty view
```

A contiguous range selects a shared view of the outer elements. For `lo..<hi` require `0 <= lo <= hi <= N`. Rebase indices to zero and restrict access to the selected interval. The example grants element bounds `[0, 100)` from the start of `part`. `part.as_ptr().elembnd()` gives `(0sz, 100sz)`. It cannot reach index 99 of the original array. A slice of rows preserves each row's type. A shared `Slice<T>` may be copied within the loan. An explicit exclusive `MutSlice<T>` borrow requires writable storage and excludes competing access. Preserve provenance, lifetime, address space and restrictions. Neither view resizes or owns its source. Making an independent array requires explicit construction and length checking.

## Open questions

- Finalize mutable view constructors, empty-view representation, multidimensional [range selection](ranges.md#future-array-and-slice-syntax), strided views and conversion APIs.
- Specify any separate logical payload-size query, explicit alternative layouts and the dynamic container API.
- Consider strided designators and an explicitly parallel generator separately. Neither changes the sequential contract above.
