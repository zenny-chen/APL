# Dispatch order and target capabilities

[SPMD domains](../language/spmd.md#dispatch-over-a-domain) · [Logical traversal](../language/ranges.md#ordered-traversal) · [Algorithm contracts](../stdlib/README.md) · [Diagnostics](diagnostics.md)

**Design direction.** Preserve the logical domain and required results through lowering. Choose a physical distribution of work that satisfies both the source contract and the target specification. Dispatch order describes how work is assigned or issued. It gives no guarantee about execution start, completion, memory visibility or progress.

## Three independent choices

| Choice | Example | What can change |
| --- | --- | --- |
| Logical traversal | `for (x, y) in domain.morton()` | The observable visit sequence and which element is first |
| Physical dispatch | `@dispatch_order(morton)` on an independent kernel | The order in which groups are assigned work |
| Storage layout | A tiled tensor representation | The address holding each logical element, subject to layout and ABI contracts |

A serial loop with an observable early exit must retain its specified prefix. An independent pointwise kernel can use different issue orders. A [parallel search](../stdlib/README.md#which-pixel-is-first) can preserve the first logical match using a reduction. Prove the legality of a change before estimating its cost. Respect dependencies, failure paths, control transfers, cleanup, atomic and volatile effects, [arithmetic order](../language/arithmetic-contracts.md#mixed-precision-and-reproducibility) and [collective participation](../language/spmd.md#divergence-and-synchronization).

## Schedule requests

**Proposed spellings.** Apply these attributes to a dispatch or its schedule. A request for order applies to the workgroup grid by default in these sketches.

```text
@tile(16usz, 16usz)
@dispatch_order(morton, level = workgroup)
@dispatch_order(linear, level = subgroup)
dispatch process_pixel over domain
```

Here a group owns one tile. Within a group the schedule proposes a linear assignment to subgroups. These are independent fields keyed by level. Reject conflicting assignments at the same level. Neither attribute changes the order of a dependent loop in the kernel.

| Request | Required compiler behavior |
| --- | --- |
| `@dispatch_order(auto)` | Choose a legal mapping based on shape, target and estimated cost |
| `@dispatch_order(linear)` | Prefer linear assignment with X varying fastest |
| `@dispatch_order(morton)` | Prefer interleaved local coordinates |
| `@dispatch_order(tiled)` | Prefer blocks of nearby points, with the tile shape supplied or chosen by the schedule |
| `@dispatch_order(morton, force = true)` | Require a matching mapping at the requested level or diagnose the unmet requirement |

A preference may fall back to another legal schedule. A forced mapping can use software remapping if it realizes the requested mapping on the target. A separate **native-only** requirement would additionally need hardware support. Its source spelling remains open. If the requirement concerns physical issue, changing IDs on an unordered scheduler alone cannot satisfy it. No request can force an incorrect implementation.

Tiling can combine with Morton order. For matrix multiplication, scheduling adjacent output tiles together may improve reuse of input panels, while a linear local assignment may suit the target matrix instructions. Input layout is a third decision. Evaluate cache capacity, shape, occupancy and remapping cost before claiming a speedup. A long thin grid may favor a linear schedule under `auto`.

## Coverage and masks

Use zero-based local coordinates in the space being scheduled. For workgroups, first derive the grid of tiles, then interleave the group coordinates. Restore the original domain origin when calculating the points seen by the kernel. A partial edge tile requires a separate validity test inside the group.

For example, a 1920 × 1080 image with 16 × 16 tiles and one point per work-item needs a 120 × 68 grid. There are 8,160 valid groups. The last row has eight valid rows of pixels in each tile. A padded 128 × 128 Morton envelope would have 16,384 group slots, including 8,224 outside the grid. A target may skip invalid subtrees, compact valid work or mask padding. It need not launch the entire envelope.

For each successful complete dispatch, ASC must establish all of the following.

1. Every valid logical point is assigned exactly once. No point is lost or duplicated. A zero extent yields no logical work.
2. Out-of-domain slots produce no observable effects, invalid accesses, calls or spurious exceptions. Guard loads as well as stores. Preserve every required physical barrier participant.
3. Coordinates, key bits, products, offsets and tile counts use sufficient precision. For a positive tile width `t`, divide `n` by `t` and add one only if the remainder is nonzero. Avoid overflowing `n + t - 1`.
4. Enforce the selected target's limits on each actual launch. A mapping that splits work must preserve global IDs, stable inputs, synchronization, resource lifetimes and the requested order.

The [reference experiment](../../experiments/README.md#domain-dispatch-and-search) compares direct key sorting with padded enumeration and checks both group and point coverage.

## Target description

The following proposed fields describe the selected execution level. A backend should record which facts are static, which require a live device and which depend on a particular launch.

| Field | Meaning |
| --- | --- |
| `supported_dimensions` | Supported ranks for each order and level |
| `max_dispatch_extent` | Per-axis limits in the target's specified units |
| `morton_coordinate_bits` | Available bits per local coordinate and limits on the combined key |
| `morton_axis_order` | Axis interleave convention, including the least significant axis |
| `supports_partial_domain` | Shapes supported without padding, including non-power-of-two extents |
| `supports_invalid_id_masking` | Where invalid slots can be suppressed and what effects the mask covers |
| `supports_dispatch_offset` | Supported origins, alignment and offset limits |
| `dispatch_granularity` | Points, subgroups, workgroups or tiles to which the order applies |

Check the group shape, aggregate size, shared storage and queue capabilities as well. A hardware order with a different axis convention can still serve independent work. A logical Morton traversal must retain the order defined by AL even on that hardware.

## Capability queries

```text
target.supports_dispatch_order(morton, 2)
target.supports_dispatch_order(morton, 3)
target.supports_native_dispatch_order(morton, 2)
target.supports_native_dispatch_order(morton, 3)

target.supports_dispatch_order(morton, domain)
target.supports_native_dispatch_order(morton, domain)
```

A rank query asks whether the target has an implementation for that rank in principle. The native query restricts the answer to hardware support. A domain query checks the concrete shape and origin under the chosen level, tiling and target profile. A positive rank answer alone cannot establish launch legality or safe reordering of a specific body.

```text
@if_enabled(target.supports_native_dispatch_order(morton, 2)) {
    select_native_candidate()
} else {
    select_portable_candidate()
}
```

Use [static selection](../language/compile-time-evaluation.md#selection-rules) only when the answer is available at compile time. For runtime dimensions or live capabilities, use an ordinary guard and validate the candidate before issuing work. If a required strategy is impossible, diagnose statically when known or reject the unsupported launch before effects begin. Record the failed constraint and any legal alternatives.

### Illustrative diagnostic

Assume a hypothetical native-only request for a **point grid** and a device accepting only power-of-two extents at that level. The dimensions here are points, unlike the tiled workgroup example above.

```text
error: requested native Morton dispatch is unavailable
domain: 1920 x 1080 points
level: point
target constraint: each extent must be a power of two
help: consider guarded padding, a software mapping or automatic selection
```

Only suggest alternatives available to the selected target. Changing a mandatory constraint requires the author's agreement.

## Lowering and evidence

- **ASIL and AIR-H** retain the domain origin, extents, coordinate types, selected logical order, algorithm contract and any required mapping. Keep a schedule preference separate from a guarantee.
- **AIR-M** chooses the tile and assignment level, records target assumptions and proves coverage, mask safety and ordering. Retain a runtime guard for unresolved capabilities.
- **AIR-L** emits native dispatch configuration or explicit coordinate decoding and guards. Check that every active point observes the correct coordinates and address calculation.
- **IDE and agent queries** expose the selected mapping, whether it is native, the reason for any fallback and the evidence for observable equivalence. Recheck target-dependent decisions after a profile change.
