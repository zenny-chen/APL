# Address spaces, aliasing and heterogeneous memory

[Pointers](pointers.md) · [Ownership](ownership.md) · [SPMD](spmd.md) · [Compiler checks](../compiler/memory-verification.md)

**Design direction.** AL can express a computation over borrowed data and leave placement and transfers to a runtime. A lower-level schedule can take responsibility for mapping, cache maintenance and completion. Both paths must satisfy the same access and lifetime contract. See [atomic operations](atomic-operations.md), [ordering and scopes](memory-ordering.md) and [cross-device synchronization](synchronization.md#cross-device-synchronization) for the corresponding concurrency rules.

## Target and resource descriptions

| Question | Source of information | Example |
| --- | --- | --- |
| Which path can address the data? | Target address space | Global load or workgroup storage |
| Which bytes back this view? | Resource identity, mapping and offsets | Two virtual addresses into one allocation |
| Where are writes available? | Memory domain and transfer rules | Host and device domains |
| Which accesses are coherent? | Target paths and selected resource properties | A host-coherent mapping |
| Can both participants operate atomically on this unit? | Common atomicity domain, operation and resource capabilities | A peer mapping permitting reads but lacking a shared RMW path |
| Who can observe an update and in what order? | Visibility scope, ordering and synchronization | Device write followed by a host read |

The target description records address widths, alignment and access-width constraints, conversion support, possible aliasing, coherence relationships, visibility, ordering and synchronization capabilities. The resource description records the actual allocation, size, alignment, permitted mappings, cache policy, visibility and maintenance granularity. Query dynamic properties from the device and allocator. A target that supports a feature need not provide it on every allocation.

```text
ptr<f32, read, global>
ptr<f32, write, global, exclusive>
ptr<ptr<f32, read, global>, read, shared>
```

The last pointer reads a pointer slot in shared memory. The inner pointer reads global memory. The proposed spelling `shared_access` denotes a sharing policy and is distinct from the address space `shared`. Target-defined spaces such as `target.tile_buffer` are extension candidates. The profile must describe their semantics before use.

## Address space conversion

`cast<U>(l, u)` changes an element view in the same address space. `addrspace_cast<Space>()` changes the address path. Preserve the underlying resource, bounds, permissions and lifetime. Neither operation copies the allocation. A missing mapping cannot be fixed by reinterpreting a pointer's bits.

```text
define HAS_GENERIC = target.supports_addrspace_cast(global, generic)
define CAST_KIND = target.addrspace_cast_kind(global, generic)
```

Proposed kinds are `identity`, `lossless`, `checked`, `mapping_required` and `unsupported`. A generic pointer may need a space tag. A downcast may require checking that tag. A host address may require an explicit device mapping. A supported kind establishes a capability. Validate the actual pointer before using it. Failure may need a checked result or a diagnostic. The precise API remains open.

## Address space alias matrix

Use one symmetric matrix per target configuration. The following example permits global and constant paths to address the same storage. A generic path can represent any listed space. These are illustrative target facts.

| Space | Global | Constant | Shared | Generic |
| --- | --- | --- | --- | --- |
| Global | May | May | No | May |
| Constant | May | May | No | May |
| Shared | No | No | May | May |
| Generic | May | May | May | May |

Unknowns are treated as May for optimization. May is not transitive. A generic pointer can address both global and shared storage even when those two specific spaces are disjoint. A connected component of May edges therefore cannot replace the matrix.

1. The backend supplies a target default.
2. The platform supplies applicable driver, mapping and runtime facts.
3. Application contracts may refine particular bindings or access intervals. Preserve the scope and evidence of each override in ASIL.

For example, two global inputs can share an allocation while a particular output is known to occupy a separate resource. A proposed function contract can record both facts.

```text
@may_alias(a, b)
@noalias(a, dst)
@noalias(b, dst)
fn combine(
    a: ptr<f32, read, global>,
    b: ptr<f32, read, global>,
    dst: ptr<f32, write, global>
) -> unit {
    dst.store(a.load() + b.load())
}
```

All three cursors must also permit the indicated access. The two read inputs may be the same location. Binding dst to that location would violate both output contracts.

A programmer can always request a more conservative analysis with `@may_alias(src, dst)`. A stronger `@noalias(src, dst)` promise needs evidence for the relevant accessed bytes and duration. Accept a static proof, an applicable trusted platform fact, a sound runtime check or a documented assumption at an explicit unsafe boundary. Reject an ungrounded strengthening in safe code. Contradictory mandatory claims need a diagnostic. A file policy cannot silently rewrite the hardware or grant a conflicting loan. The exact file-policy spelling is open.

Check intervals in common storage coordinates. For nonempty [a, b) and [c, d), disjointness holds when b ≤ c or d ≤ a. Empty intervals overlap nothing. Comparing virtual addresses from unrelated mappings cannot establish this result. A scheduler may use [loop versioning](../compiler/memory-verification.md#optimization-and-evidence) when overlap is permitted.

## Sharing, reads and writes

Access mode answers which operations are permitted. Exclusivity describes competing accesses. A shared writable route requires ordered access, appropriate mutual exclusion, disjoint worker regions, a permitted atomic operation or equivalent evidence of race freedom. A May edge is no such evidence.

Consider a load through a read-only constant path, a store through a writable global path and a second load through the first path. Assume the profile allows this sharing. A possible alias blocks reusing the first value without additional proof. Where the paths lack coherence, emitting another load alone may still be insufficient. Supply the required synchronization and maintenance, choose a legal alternative path or reject the combination. If the storage must remain immutable for the dispatch, reject the write itself.

## Maintenance granularity

A disjoint split permits independent element accesses under the ordinary loan rules. It does not imply independent cache maintenance. Consider a fully mapped 256-byte non-coherent allocation, with origin zero and a 128-byte maintenance granule. Split the byte view at 64.

| Child | Authorized allocation bytes | Maintenance footprint for the full child |
| --- | --- | --- |
| Left | [0, 64) | [0, 128) |
| Right | [64, 256) | [0, 256) |

A host flush on the left can conflict with device activity on the right. For an atom-based profile and a nonempty interval [L, U) relative to the allocation's alignment origin, round L down and U up to multiples of G, the maintenance granule. Treat empty intervals as no work. Check arithmetic for overflow. Respect mapping boundaries and the target's allocation-tail rule. Do not silently clamp an invalid request to an arbitrary submapping.

`p.bytebnd()` is relative to the current pointer. The proposed `p.maintenance_bounds()` returns the maintenance footprint of its authorized view in allocation-relative bytes. It neither expands the loan nor authorizes touching neighboring data. A suballocation beginning at byte 64 keeps that offset when computing alignment. Backends may need separate results for different paths and maintenance operations.

Obtain the granule from the target and resource. Page alignment is an optional partitioning policy for mapping or device access. Ordinary `split_at_mut(k)` need not waste a page per slice. Possible resource queries include `buffer.page_size()`, `buffer.maintenance_granularity()`, `buffer.mapping_granularity()` and `buffer.required_split_alignment()`. A proposed `split_for_device_access(index)` checks the effective partition requirements. A device partition may require element, page, maintenance and DMA alignment. With a common origin, the least common multiple satisfies all four. Confirm that the actual split respects each origin when mappings differ. Otherwise separate the allocations, coordinate maintenance or serialize the conflicting uses.

A concrete reference for this example is Vulkan's [flush](https://docs.vulkan.org/refpages/latest/refpages/source/vkFlushMappedMemoryRanges.html), [invalidate](https://docs.vulkan.org/refpages/latest/refpages/source/vkInvalidateMappedMemoryRanges.html) and [mapped range](https://docs.vulkan.org/refpages/latest/refpages/source/VkMappedMemoryRange.html) rules. Other targets describe their own operations.

## Asynchronous leases

In the high-level model a call such as `gpu.execute(transform, ref input)` can arrange placement, transfers, synchronization and cleanup. An explicit schedule might instead use the following sequence for two separate resources. The sketch assumes mapped resources, initialized inputs, valid output slots and a successful full output write.

```text
if (!input.is_host_coherent()) {
    input.flush()
}
let completion = gpu.dispatch(kernel, input.as_ptr(), output.as_mut_ptr())
completion.wait()
if (!output.is_host_coherent()) {
    output.invalidate()
}
consume(output.as_ptr())
```

- Flush makes relevant host writes available under the profile. A range overload uses a half-open byte interval.
- Dispatch and successful wait must provide the necessary execution and memory-domain dependencies in this example. Invalidate alone never waits for a device.
- Invalidate makes synchronized device updates visible to the host under the profile. Protect dirty host data before invalidating. Coherence can remove explicit cache operations while execution ordering remains necessary.

A submitted operation holds a lease on the referenced storage, permissions and mappings until the last relevant device access completes. A kernel invocation returning `unit`, enqueue acknowledgement, timeout, cancellation request or dropping the event handle does not establish completion. While leased, prohibit release, incompatible host access, relocation, remapping and pool reuse. Multiple consumers require all relevant completions. Validate readback visibility separately from release eligibility.

An implementation can require a join, transfer the owner to the operation, or retain it in a runtime that defers reclamation. Failure paths must keep the lease until access has actually stopped. A partially written result cannot be published as a fully initialized buffer. [Escape contracts](escape.md#three-ways-to-submit-input) distinguish borrowed, transferred and copied inputs. The design of completion tokens, cancellation and scoped error handling remains open.
