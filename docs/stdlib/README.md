# Astra standard library

[Project overview](../../README.md) · [Range values](../language/ranges.md) · [SPMD](../language/spmd.md) · [Dispatch order](../compiler/dispatch-order.md)

**Design direction.** Make common algorithms part of the standard library from the start. A programmer should be able to ask for the first matching pixel, a prefix sum or a matrix product and specify the properties that matter to the caller. A reviewer or an AI agent should be able to inspect those properties without loading a device implementation.

Keep the source language small. Give library operations typed signatures, contracts and reference behavior. Preserve recognized algorithms in ASIL and AIR-H so ASC can select an implementation after it knows the execution environment. Recognition depends on a resolved declaration and its contract. A user function with the same name receives no special treatment.

## Proposed module map

The modules and call spellings below are design proposals. This repository currently contains design notes and reference experiments.

| Module | Initial scope | Examples or related design |
| --- | --- | --- |
| `std.math` | Elementary functions, trigonometry, exponentials and logarithms | Accuracy, domain errors and [exceptional values](../language/arithmetic-contracts.md) |
| `std.bit` | Bit tests, permutations and scalar reductions | [`bit.test` and `bit.reduce_or`](../language/bit-operations.md) |
| `std.numeric` | Conversions, precision and saturation | [Conversion policies](../language/conversions.md) |
| `std.range` | Intervals, strides, reversal and multidimensional coordinates | [`Range<T>` and `RangeND<T, N>`](../language/ranges.md) |
| `std.algorithm` | Search, sort, map, scan and reduction | [Algorithm contracts](#algorithm-contracts) |
| `std.linalg` | Vector and matrix operations | [Matrix product](../../README.md#al-source-language) |
| `std.tensor` | Tensor operations, shapes and reductions | [Arithmetic and accumulation](../language/arithmetic-contracts.md#mixed-precision-and-reproducibility) |
| `std.signal` | FFT, convolution and filtering | Transform direction, scaling and boundary handling |
| `std.geometry` | Spatial transforms and intersection tests | Coordinate conventions and boundary inclusion |
| `std.parallel` | Parallel algorithms, task partitioning and synchronization | [SPMD domains](../language/spmd.md#dispatch-over-a-domain) |
| `std.memory` | Owned storage, views, layouts and transfers | [Ownership](../language/ownership.md) and [memory domains](../language/memory-domains.md) |
| `std.hardware` | Target features, limits and native support | [Dispatch capabilities](../compiler/dispatch-order.md#capability-queries) |

These groupings allow existing built-ins to keep their AL spellings. The module and import design will determine how library names become visible.

## Array construction

[Fixed arrays](../language/arrays.md) provide `repeat`, `generate`, `fill_remaining`, `from_indexed` and `from_ranges`. All construct complete arrays. Index and range lists describe the inputs to construction. The result still has N elements. The [reference cases](../../experiments/README.md#array-initialization-and-struct-identity) make the observable evaluation counts explicit.

## Algorithm contracts

```text
let total = reduce_sum(data)
let peak = reduce_max(data)
let prefix = inclusive_scan(data, add.wrap)
let result = map(data, transform)
let index = find_first(data, predicate)
```

A proposed library entry should specify enough behavior to choose among scalar, vector and device implementations.

| Operation | What a caller needs to know |
| --- | --- |
| `reduce_sum` | Accumulator type, identity, overflow behavior, rounding and permitted association |
| `reduce_max` | Empty input behavior and comparisons involving NaNs or signed zero |
| `inclusive_scan` | Combination order and the prefix attached to each output position |
| `map` | Input and output correspondence, effects, aliasing and failure behavior |
| `find_first` | Logical order, invocation guarantees and representation of absence |
| `find_any` | Set of acceptable results, predicate requirements and representation of absence |

For example, an inclusive scan of `[250u8, 10u8, 1u8]` with `add.wrap` yields `[250u8, 4u8, 5u8]`. A tree reduction of floating values requires separate permission to reassociate operations. An accelerator's native reduction must still satisfy the selected [arithmetic contract](../language/arithmetic-contracts.md#mixed-precision-and-reproducibility).

## Which pixel is first?

Assume `pixel_matches` is a total, deterministic predicate on a coordinate tuple. It reads a stable image, has no observable side effects and can be evaluated independently at any valid point.

```text
let domain = Range2D(0usz..<4usz, 0usz..<4usz)
let a: Optional<(usize, usize)> = find_first(domain, pixel_matches)
let b = find_first(domain.morton(), pixel_matches)
let c = find_any(domain, pixel_matches)
```

Suppose exactly two points match.

| Point | Linear position, X fastest | Morton key, X in even bits |
| --- | ---: | ---: |
| `(2, 0)` | 2 | 4 |
| `(0, 1)` | 4 | 2 |

- `a` must be `some((2, 0))`. This remains true if the GPU dispatches workgroups in Morton order.
- `b` must be `some((0, 1))`. Here the caller explicitly selected a different logical traversal.
- `c` may contain either matching coordinate. It must contain one if a match exists.
- All three return [`none`](../language/optional.md) for an empty domain or no match.

For `a`, assign each matching point its logical linear position. Reduce the candidates by minimum, ignoring absent candidates. Return the winning coordinate or `none`. The first worker to finish cannot decide the result. For `b`, compare logical Morton keys instead. Carry validity separately so that a legal maximum key cannot collide with a missing result. If a flat key would overflow, compare the coordinates in the required order or use an exact wider representation.

A scalar ordered search can stop after its first success. Evaluating further predicates in parallel needs evidence that those evaluations are permitted. A predicate that records each visit, reads a volatile register, can fail or may never terminate can make speculative evaluation observable. Preserve the required prefix or decline the parallel schedule. The [reference experiment](../../experiments/README.md#domain-dispatch-and-search) checks the pure case.

## What ASIL exposes

For a larger instance of the same linear search, an agent can request `semantic.get_algorithm("F4096")`. The following records illustrate a possible projection of one resolved example. `F4096` identifies this search, separate from the README's matrix product.

```json
{
  "symbol": "F4096",
  "revision": 1,
  "algorithm": "find_first",
  "domain": "Range2D<usize>",
  "shape": [64, 64],
  "traversal": "linear_x_fastest",
  "predicate": "pixel_matches",
  "predicate_effects": "pure",
  "result": "Optional<(usize, usize)>",
  "deterministic": true,
  "parallelizable": true,
  "evidence": ["total_predicate", "stable_input", "independent_evaluation"]
}
```

An optimization review can separately request `semantic.get_schedule("F4096", "MyGPU")` at the same revision.

```json
{
  "symbol": "F4096",
  "revision": 1,
  "target": "MyGPU",
  "dispatch_order": "morton",
  "level": "workgroup",
  "workgroup_size": [16, 16, 1],
  "reduction": "min",
  "index_space": "logical_linear",
  "native_dispatch": true
}
```

The example uses a 4 × 4 grid of 16 × 16 workgroups for a 64 × 64 image. A different group shape can change the schedule while preserving the answer. A change from `find_first` to `find_any` changes the permitted answers and invalidates dependent assumptions. Missing evidence in a partial query remains unknown. See [ASIL revisions](../../README.md#editing-and-invalidation).

## From a library call to target code

| Stage | Search example |
| --- | --- |
| AL and ASIL | Expose the matching predicate, domain, result and required first element |
| AIR-H | Retain the search operation, logical order, effects and proof obligations |
| AIR-M | Choose a serial early exit or a legal parallel minimum, then select groups, tiles and guards |
| AIR-L and target code | Materialize safe indices, compare valid candidates and construct the optional result |

A contribution should include a small reference computation, a distinguishing input, an empty case and an invalid optimization. A proposed speedup also needs a target profile, measurements and a correctness check. See [experiments](../../experiments/README.md) and [benchmarks](../../benchmarks/README.md).
