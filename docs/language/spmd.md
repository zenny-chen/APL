# SPMD as a first-class programming model

[APL overview](../../README.md#al-source-language) · [Control flow](control-flow.md) · [Reduction domains](bit-operations.md#reduction-domains) · [Target lowering](../compiler/calling-conventions.md)

**Design direction.** AL supports single program, multiple data (SPMD) alongside sequential functions and tensor algorithms. The author specifies a program for one logical invocation and a dispatch domain. ASC can execute the same domain on a scalar CPU, a vectorized CPU, a GPU or another capable target. The logical invocation count is independent of physical SIMD width and worker count.

| Model | What the author expresses | What a schedule can choose |
| --- | --- | --- |
| Sequential | Ordered control flow in a function | Instructions, registers and legal optimizations |
| SPMD | A body, an invocation domain and per-invocation effects | CPU tasks, SIMD packets, GPU workgroups or scalar iteration |
| Tensor | Shapes, element operations, reductions and numerical constraints | Tiling, fusion and supported accelerator operations |

All three may appear in one source module. An ordinary function remains sequential within each caller. A dispatch establishes a new invocation domain. A tensor operation retains its shape and arithmetic contract inside or outside an SPMD program.

## One program, many invocations

**Proposed syntax.** This one-dimensional example assumes read-only input, writable output, disjoint storage, an output at least as long as the input and a shared scalar parameter. The launch syntax and completion APIs remain proposals. Assume `input` is a `Slice<f32>` and `output` a writable `MutSlice<f32>` binding.

```text
@spmd
fn transform(input: ref Slice<f32>, output: ref mut MutSlice<f32>, scale: f32) -> unit {
    let i = invocation.global_id.x
    output[i] = input[i] * scale
}

dispatch transform(ref input, ref mut output, 2.0f32) with {
    global_size: input.count()
}
```

The [argument modes](functions.md#passing-a-view) apply to the **dispatch**. Partition the output loan into disjoint per-invocation writes or prove equivalent access restrictions. Never give each invocation a simultaneous exclusive loan over the entire output. For a successful dispatch of size N, the example performs one logical write for each index in `[0, N)`. Zero size produces no invocations. Each invocation owns its local bindings. The program may rely on the index and the specified memory relationships. It cannot rely on which invocation starts first, simultaneous execution or a particular device width.

For this independent kernel a scalar reference is sufficient. Here `input.count()` returns `usize`.

```text
for i in 0usz..<input.count() {
    output[i] = input[i] * 2.0f32
}
```

An invocation's `-> unit` describes its normal result. It does not signal that the entire dispatch has finished. A host must observe completion before reading the output. An asynchronous implementation must retain each region through its [last possible use](escape.md#staged-completion). The [synchronization draft](synchronization.md#cross-device-synchronization) describes the required completion dependency.

See [asynchronous leases](memory-domains.md#asynchronous-leases) for release and visibility rules. [Disjoint slices](ownership.md#reborrowing-and-splitting) can still share a maintenance granule.

## Dispatch over a domain

**Proposed syntax.** An explicit [range domain](ranges.md#multidimensional-domains) can supply the shape and coordinates of a dispatch. The following sketches assume independent SPMD entries with their data arguments already supplied. Each consumes one logical point through its invocation context.

```text
let domain = Range2D(0usz..<width, 0usz..<height)
dispatch process_pixel over domain
```

A volume uses the same dispatch form with a rank-three domain.

```text
let domain = Range3D(
    0usz..<width,
    0usz..<height,
    0usz..<depth
)

dispatch process_volume over domain
```

For a domain beginning at zero, each axis of the logical global ID identifies the corresponding point directly. A nonzero domain such as `Range2D(10usz..<13usz, 20usz..<22usz)` has a 3 × 2 launch extent. The first local coordinate `(0, 0)` maps to point `(10, 20)`. Preserve this distinction when tiling or splitting a launch. The syntax for querying a mapped point separately from an invocation ID remains open.

The earlier `global_size` form gives the extent of a zero-based domain. The `over` form makes the domain reusable in a sequential reference and in a dispatch. Both obey the same memory, grouping, lease and completion obligations. An ordinary `for` has an observable traversal order. A dispatch has no implicit serial order among invocations.

Returning to the two-dimensional example, a schedule can request a tile shape and group order.

```text
@dispatch_order(morton)
@tile(16usz, 16usz)
dispatch process_pixel over domain
```

ASC can partition the logical work into CPU tasks or SIMD packets, GPU workgroups, DSP blocks or supported NPU tiles. Device support, padding and [dispatch-order constraints](../compiler/dispatch-order.md) govern the physical mapping. A preference for Morton scheduling cannot change a [first-match result](../stdlib/README.md#which-pixel-is-first).

## Mapping and tail lanes

For N = 10, the following schedules must agree on the ten outputs.

| Schedule | Physical work | Required handling |
| --- | --- | --- |
| Scalar CPU | Ten iterations | One logical invocation per iteration |
| CPU SIMD, width 4 | Three packets | The last packet performs memory operations only for IDs 8 and 9 |
| Multicore CPU | Several ranges | Ranges cover the domain exactly once regardless of work stealing |
| GPU, group size 8 | Two physical groups | Guard both loads and stores for padded IDs 10 through 15 |
| DSP | Vector loop and remainder | Preserve the same index mapping and arithmetic |
| NPU | Optional graph lowering | Require a supported equivalent operation and compatible layout, precision and effects |

The last two CPU SIMD lanes and the six padded GPU lanes must cause no out-of-domain memory effects. A masked store cannot repair an earlier out-of-bounds load. If hardware cannot suppress the loads, use a guarded scalar tail or another legal schedule. A backend can skip launching a zero-sized grid.

### Divergence and synchronization

A scalar `bool` may vary by invocation. A CPU backend can execute branches under masks. A GPU may use native divergent control flow. In either case, inactive lanes must not produce the suppressed path's observable effects. A compiler may use uniform storage for a value only when it proves uniformity over the relevant domain.

Keep scalar bit reduction, subgroup voting and workgroup reduction distinct. A branch's active mask alone does not define a workgroup barrier's participants. The initial portable subset requires every participating work-item to reach the same dynamic barrier instance in the same order. Reject unsupported non-uniform uses with a diagnostic.

```text
# Unsafe if the workgroup requires participation from every physical work-item.
if (i < n) {
    stage(i)
    barrier()
}
```

For a padded group, guard the data operation and keep the barrier reachable for every required participant. If shared data is read afterwards, initialize any padded slots that might be read with valid neutral values.

```text
if (i < n) {
    stage(i)
}
barrier()
if (i < n) {
    consume_own_slot(i)
}
```

Here `barrier()` is an execution rendezvous. For communication through shared storage, use a [barrier with memory semantics](synchronization.md#fences-and-barriers). A group-aware program must specify its grouping and participation requirements before ASC can change group shape. A scalar loop over whole invocations is insufficient for a barrier-dependent program. It may require phase splitting, preserved per-invocation state and shared memory, or rejection on that target.

## What the toolchain preserves

| Layer | Required information |
| --- | --- |
| AL and ASIL | Identify an SPMD entry separately from an ordinary call. Expose domain, access and participation requirements to the caller. |
| AIR-H | Keep logical invocations, effects, tensor operations and numerical guarantees. |
| AIR-M | Choose a legal schedule, partition work, derive masks and check synchronization. |
| AIR-L and backend | Materialize indices, vector instructions, address spaces, guards and device calling conventions. |

A JIT and an ahead-of-time compiler must agree on the program contract. A device preference may change scheduling. It cannot silently permit a data race, narrower precision or reordered floating-point reductions. On an unsupported target, select a permitted equivalent implementation or identify the failed requirement. A portable graph region may qualify for an NPU even when the surrounding kernel does not.

## Test cases and open decisions

- Run the scale example with widths 1, 4, 8 and 32 at sizes 0, 1, width minus one, width, width plus one and 10. Compare every write with the scalar reference and check every load address.
- Give alternating invocations opposite Boolean conditions. Verify that each invocation performs only its selected effect.
- Use a partial final group to distinguish a guarded data operation from a divergent barrier. Check that collective rewrites preserve the same dynamic participants.
- Finalize mapped coordinate access, subgroup width guarantees and overlapping slices alongside [atomic access rules](access-modes.md).
- Distinguish [target capability, kernel requirement and dispatch guarantee](synchronization.md#three-levels-for-future-gpu-and-npu-lowering) before specifying detailed GPU or NPU lowering.
