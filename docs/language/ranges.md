# Range values and multidimensional domains

[Control flow](control-flow.md#range-loops) · [Range contracts](range-contracts.md) · [SPMD](spmd.md#dispatch-over-a-domain) · [Dispatch order](../compiler/dispatch-order.md) · [Standard library](../stdlib/README.md)

**Design direction.** A range is a first-class value. Bind it, pass it to a function, return it, or use it as an iteration domain. Its bounds describe which values belong to the domain. A traversal specifies the order in which an ordered consumer sees them. A schedule describes how to perform the work.

## Integer ranges

```text
fn byte_domain() -> Range<u8> {
    0u8..=255u8
}

fn process_range(r: Range<usize>) -> unit {
    for i in r {
        process(i)
    }
}

let bytes = byte_domain()
process_range(0usz..<1024usz)
```

`Range<T>` accepts supported [integer types](integer-types.md). Capture the bounds by value at construction, evaluating them once in source order. Reusing the range does not reevaluate an endpoint or consume a shared cursor. The logical fields are immutable even if a `var` can later hold a different range.

| Logical field | Type | Meaning |
| --- | --- | --- |
| `lower` | `T` | Inclusive lower endpoint |
| `upper` | `T` | Written upper endpoint |
| `inclusive` | `bool` | True for `..=`, false for `..<` |

These fields specify the available information. ASC may elide the object or specialize for a known endpoint mode. No fixed structure layout or ABI follows. In particular, keep `255u8` and the closed endpoint mode for `bytes`. Constructing a `u8` successor would lose the full domain.

### Traversal types

| Value | Example | Sequence |
| --- | --- | --- |
| `Range<u8>` | `0u8..=10u8` | 0 through 10 |
| `StridedRange<u8>` | `(0u8..=10u8).step(4u8)` | 0, 4, 8 |
| `ReversedRange<u8>` | `(0u8..=10u8).reversed()` | 10 through 0 |
| `ReversedStridedRange<u8>` | `(0u8..=10u8).step(4u8).reversed()` | 8, 4, 0 |

Use a positive stride with the [range loop rules](control-flow.md#range-loops). Reject zero even on an empty range. Reversal starts at the last **visited** element. It preserves membership and cardinality. An empty traversal stays empty. A strided membership test checks both interval membership and the offset from `lower` modulo the stride. The example contains 8 and excludes 9 and 10. Implement distance calculations without overflowing `T`.

The four names distinguish traversal types in AL. A common `Reversed<R>` representation behind the two reverse forms remains a design option.

### Queries and counts

| Operation | Result | Contract |
| --- | --- | --- |
| `r.is_empty()` | `bool` | True when there is no first element |
| `r.contains(x)` | `bool` | Test membership without enumerating the range |
| `r.contains_range(s)` | `bool` | Every member of `s` belongs to `r` |
| `r.overlaps(s)` | `bool` | At least one element belongs to both |
| `r.intersection(s)` | `Range<T>` | The common elements, possibly empty |
| `r.count_checked()` | `Optional<usize>` | Exact count when representable, otherwise `none` |
| `r.count_as<U>()` | `U` | Exact count in the requested supported integer type |

The three binary interval operations above take contiguous ranges of the same element type. An empty interval is contained in every interval and overlaps none. For example, `(0u8..<4u8).intersection(4u8..=7u8)` is empty. Keep set operations on general strided sequences open.

For a positive stride `s` and a nonempty ascending interval, let `d` be the mathematical difference `upper − lower`. A closed traversal has `1 + floor(d / s)` values. A half-open traversal has `1 + floor((d − 1) / s)`. Determine emptiness first. Empty ranges return `some(0usz)` from `count_checked()`. The formulas describe mathematical integers and require no specific machine counter.

```text
let bytes = 0u8..=255u8
let n = bytes.count_as<u16>()       # 256u16
let bad = bytes.count_as<u8>()      # Error. The range is valid, the count does not fit.

let all = 0u64..=18446744073709551615u64
let size = all.count_checked()      # none on a 64-bit usize target
@if_enabled(target.supports_uint(128)) {
    let exact = all.count_as<UInt<128>>()    # 2^64
}
```

Check `count_as<U>()` directly against `U`, without first requiring a successful `usize` conversion. Diagnose a statically known failure and guard a dynamic one. Never truncate, wrap or saturate the result. Iteration, emptiness and membership are available even when the count cannot fit in `usize`.

## Constant ranges

```text
define VALID_ALPHA = 0u32..=255u32
define TILE_RANGE = 0usz..<16usz

@range(VALID_ALPHA)
var alpha: u32 = 128u32

@unroll(force = true)
for i in TILE_RANGE {
    process_tile<i>()
}
```

A constant range can supply a [value contract](range-contracts.md#named-ranges) or a statically known iteration sequence. Only [forced complete expansion](../compiler/loop-expansion.md#constant-indices) grants a constant index to each copy of an ordinary runtime loop. A named range alone does not.

## Multidimensional domains

`RangeND<T, N>` describes the Cartesian product of `N` integer ranges in axis order. The proposed [aliases](type-system.md#generic-aliases) use a positive, statically known rank and one coordinate type. In the examples `width`, `height` and `depth` have type `usize`.

```text
type Range2D<T> = RangeND<T, 2>
type Range3D<T> = RangeND<T, 3>

let image_domain = Range2D(0usz..<width, 0usz..<height)
let volume = Range3D(0usz..<width, 0usz..<height, 0usz..<depth)

for (x, y) in image_domain {
    output[y, x] = process(input[y, x])
}

for (x, y, z) in volume {
    process_voxel(x, y, z)
}

dispatch process_volume over volume
```

The two- and three-axis constructors infer `T` from compatible axes. A range loop destructures each coordinate into immutable bindings of type `T`. A mismatched tuple arity is an error. In the image example the domain yields `(x, y)` and the array accepts `[row, column]`. Coordinate order alone implies no storage layout.

The extent of an axis is its mathematical count. The domain count is the product of the extents. If any axis is empty, the count is zero, even if another extent alone exceeds `usize`. Test emptiness before rejecting an oversized product. Apply the checked count rules to the final product. A backend also checks per-axis launch limits and the widths of all address calculations.

### Ordered traversal

The default logical traversal advances axis zero fastest, then axis one and so on. In 2D the linear position is `local_y × width + local_x`. In 3D it is `(local_z × height + local_y) × width + local_x`. Coordinates are relative to the domain origin for this calculation. The body receives the original coordinates.

```text
let window = Range2D(10usz..<13usz, 20usz..<22usz)
for (x, y) in window { visit(x, y) }
for (x, y) in window.morton() { visit(x, y) }
```

For explicit `.morton()` traversal, order points by increasing interleaved bits of their **local** coordinates. Starting at the least significant bit, take X, Y and then Z if present, repeating for each bit plane. Skip keys whose decoded coordinates fall outside the domain. This defines an order even when the key is wider than a machine integer.

| Visit | Default | Morton | Morton key |
| ---: | --- | --- | ---: |
| 0 | (10, 20) | (10, 20) | 0 |
| 1 | (11, 20) | (11, 20) | 1 |
| 2 | (12, 20) | (10, 21) | 2 |
| 3 | (10, 21) | (11, 21) | 3 |
| 4 | (11, 21) | (12, 20) | 4 |
| 5 | (12, 21) | (12, 21) | 6 |

Key 5 decodes to local `(3, 0)` and has no visit. A Morton key can differ from a dense ordinal. Each complete traversal visits every valid point exactly once. An early exit observes the prefix of the selected order. A [physical dispatch preference](../compiler/dispatch-order.md) cannot change this prefix.

For a complete 4 × 4 example, read each row from X = 0 to X = 3. The values are visit positions.

| Local Y | Linear positions | Morton positions |
| ---: | --- | --- |
| 0 | 0, 1, 2, 3 | 0, 1, 4, 5 |
| 1 | 4, 5, 6, 7 | 2, 3, 6, 7 |
| 2 | 8, 9, 10, 11 | 8, 9, 12, 13 |
| 3 | 12, 13, 14, 15 | 10, 11, 14, 15 |

### Array designators

[Range initialization](arrays.md#range-initialization) assigns one value to each selected interval of indices. `i..=i` selects a single slot, while `i..<i` selects none. Adjacent half-open intervals are disjoint. Two closed intervals sharing an endpoint overlap there.

### Future array and slice syntax

```text
let region = image[100usz..<500usz, 200usz..<600usz]
let same_region = image[Range2D(100usz..<500usz, 200usz..<600usz)]
```

**Proposal.** Allow a domain value in place of a list of per-axis intervals, in the array's declared axis order. Both sketches select 400 × 400 elements if the extents permit. Slicing must preserve bounds, strides, access rights, storage contracts and borrow lifetimes. [Contiguous outer ranges](arrays.md#borrowing-a-slice) already yield borrowed views. Multiaxis view syntax, mixed stride and reversal across axes, and general rank limits remain open.
