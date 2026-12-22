# Atomic capabilities and lowering contracts

[Atomic operations](../language/atomic-operations.md) · [Memory ordering](../language/memory-ordering.md) · [Access modes](../language/access-modes.md) · [Progress](../language/synchronization.md#forward-progress) · [Optimization and evidence](atomic-optimization.md)

**Compiler proposal.** Preserve the source guarantee through ASIL and AIR. Then choose an implementation using both the target profile and the actual allocation. The records and instructions here illustrate proposed interfaces. Target-specific GPU and NPU lowering rules remain open.

## Capability questions

| Query | Required answer |
| --- | --- |
| `target.supports_atomic_add<f32>()` | A legal implementation exists in the specified context |
| `target.supports_native_atomic_add<f32>()` | The profile provides a matching native primitive |
| `target.is_atomic_lock_free<u64>()` | The relevant implementation has a lock-free progress guarantee |
| `target.atomic_implementation<u32>(atomic_op.compare_exchange)` | Which strategy is selected for this request? |

Keep these answers independent. For a concrete lowering report, include the chosen implementation and whether the result is static, guarded or unresolved. A native instruction can need extra synchronization or an erratum workaround. A software CAS loop can be lock-free. Do not infer wait freedom or interrupt safety from either answer. Short queries such as `target.supports_atomic<u32>()`, `target.supports_atomic_cas<u64>()` and `target.supports_atomic_exchange<UInt<128>>()` describe a profile or a specific operation. A width-only query cannot authorize an arbitrary operation on a particular allocation.

```text
define HAS_ADD = target.supports_atomic<f32>(
    atomic_op.add,
    address_space.global,
    memory_scope.device,
    memory_order.relaxed
)

@if_enabled(HAS_ADD) {
    accumulate()
} else {
    reduce_in_stages()
}
```

The [selected branch](../language/compile-time-evaluation.md#selection-rules) can execute at runtime. Check that the element type exists before instantiating an operation query. For a full decision include the operation, type and representation, address space, participants, alignment, order pair for CAS, scope, access effects, arithmetic contract, required progress, target revision and implementation policy. A compile-time answer covers only facts known to the target profile. A legal staged algorithm must separately satisfy the requested arithmetic and synchronization semantics.

Consult runtime facts for dynamic placement, mapping, permissions, coherence and peer topology. Proposed queries include `device.supports_peer_atomic(other_device)`, `resource.supports_atomic<u64>(atomic_op.add, memory_scope.system)`, `target.supports_atomic_wait<u32>()` and `target.supports_thread_yield()`. A resource may exclude a mechanism the device supports. Never treat an unknown fact as proof.

## Alignment and granularity

| Quantity | Example query | Use |
| --- | --- | --- |
| Ordinary alignment | [`alignof(u64)`](../language/integer-types.md#width-storage-and-alignment) | Layout and ordinary accesses |
| Atomic alignment | `target.atomic_alignment<u64>(address_space.global)` | Eligibility of an actual atomic address |
| Operand width | `target.atomic_access_width<u32>()` | Width of the logical atomic operation in bits |
| Arbitration granularity | `target.atomic_arbitration_granularity<u32>()` | Optional performance information about possible contention |
| Cache line and transaction width | Profile-specific fields | Locality and traffic estimates |
| Maintenance granule | `buffer.maintenance_granularity()` | Coverage of cache maintenance |

An illustrative target can have a 32-bit operand, 4-byte required alignment, 32-byte arbitration region, 128-byte cache line and 256-byte maintenance granule. Adjacent independent counters can still contend. Banking or address hashing may prevent a single arbitration number. Report unknown or a profile-specific model. Do not infer a correctness guarantee, overlap or a fixed cost from this hint.

For consecutive elements with base B, stride S and required alignment A, check `(B + i × S) mod A = 0` for every selected index with checked arithmetic. For a nonempty contiguous run, an aligned first address and S divisible by A suffice. A **synthetic** profile with B = 4096, S = 8 and A = 16 accepts even indices and rejects odd ones. A different supported width can require a different alignment. Repartitioning cannot preserve an indivisible wider snapshot by itself.

- `p.is_atomic_aligned()` checks only the effective address against the applicable atomic alignment.
- `p.supports_atomic_access()` checks the applicable access context, including width, alignment, space, scope, resource capabilities and mapping. Use `p.supports_atomic_access(atomic_op.add, memory_scope.device)` to narrow the question.
- Neither query reads the device register, initializes storage, establishes a loan or authorizes an out-of-bounds access. Validate the full [access obligations](memory-verification.md#access-obligations). Hoist checks only while their inputs remain valid.

## Implementation strategies

| Candidate `atomic_impl` | Required evidence |
| --- | --- |
| `native` | Matching operation, width, representation, ordering, scope and effects |
| `native_with_workaround` | Matching primitive plus all applicable silicon and environment restrictions |
| `cas_loop` | Compatible CAS, correct retry computation, observable effects and progress |
| `ll_sc_loop` | Valid reservation, retry and ordering protocol for the same observers |
| `irq_masked` | All competing accesses excluded by the applicable local mask, correct restoration and privilege |
| `software_lock` | Explicit permission, interoperable locking by all aliases, suitable scheduling and re-entry guarantees |
| `unsupported` | Diagnose or use a separately authorized algorithm |

A module cannot privately emulate an operation with a lock while a peer bypasses that lock with a direct instruction. Check compatible access to the same atomic unit across modules, compiler versions, foreign interfaces and devices. Never silently introduce a blocking lock into a lock-free contract. A proposed `@requires_lock_free` on a function requires evidence for covered primitive operations across reachable paths. A software mutex fails that check. Passing the primitive check alone cannot establish that the entire algorithm is lock-free.

A floating instruction needs a second eligibility check. For example, the [PTX atomic instruction specification](https://docs.nvidia.com/cuda/parallel-thread-execution/index.html#parallel-synchronization-and-communication-instructions-atom) distinguishes `atom.add.f32` without `.noftz` on global and shared memory. The global form flushes subnormal inputs and results while the shared form preserves them. A target with that global instruction alone cannot use it to implement strict preserving addition. Check [floating RMW effects](../language/atomic-operations.md#floating-point-atomics) before substituting a retry loop.

## Silicon errata

```yaml
target:
  architecture: blackfin
  processor: BF561
  silicon_revision: "0.5"
  errata: ["05000477", "05000412", "05000416"]
  atomic:
    test_set:
      native: true
      implementation: native_with_workaround
```

This partial illustrative record flags the need for [revision-specific checks](../language/volatile-and-mmio.md#hardware-regression-examples). Include cache policy, address placement, privilege and interrupt exclusions when selecting a sequence. A native test-and-set may also report success rather than the old flag. Map the flag representation and polarity to the [AL result](../language/atomic-operations.md#operation-results).

Candidate `target.has_erratum("05000477")` and `target.requires_atomic_workaround()` expose profile information. Preserve leading zeroes in identifiers. ASC applies mandatory remedies even when the program never queries them. Unknown revision or unavailable privileges require a conservative legal path, runtime selection or rejection.

## ASIL and the Atomic Contract Table

For the [ticket counter](../language/atomic-operations.md#a-ticket-counter), an illustrative query response uses a profile with four-byte atomic alignment. The symbol, field origins and analysis evidence belong to the snapshot. Assume `next` resides in global storage.

```json
{
  "revision": 43,
  "symbol": "F1024",
  "operation": "atomic.fetch_add",
  "element": "u32",
  "width_bits": 32,
  "alignment_bytes": 4,
  "address_space": "global",
  "storage": "B7",
  "range_bytes": [0, 4],
  "access": {"read": true, "write": true, "atomic": true, "volatile": false},
  "contract": {"order": "relaxed", "scope": "device", "arithmetic": "wrap"},
  "origins": {"order": "argument", "scope": "argument"},
  "result": "previous_value"
}
```

Extend the [pointer record](memory-verification.md#semantic-record) with applicable fields. For CAS preserve both orders, representation comparison, weak versus strong and both tuple results. For fences and barriers record ordered spaces, compiler constraints, participation and dynamic instance separately. For waiting record progress and blocking effects. A static contract contains no runtime storage identity.

In AIR, intern resolved semantic fields in an **Atomic Contract Table**, analogous to the [arithmetic table](semantic-analysis.md#air-contract-table). Retain policy provenance separately for diagnostics. Share only equivalent entries. Keep operation-specific operands, dynamic region identities, loans and proof references on uses. A floating entry can reference its arithmetic contract. Proposed AIR notation follows.

```text
AC0 = { order = relaxed, scope = device, space = global, volatile = false }
AC1 = { order = acq_rel, scope = device, spaces = [shared, global] }

%old = atomic.add.u32 %ptr, 1 [AC0]
fence.compiler [memory]
barrier.workgroup [AC1]
```

AIR-H retains semantic operations, potentially including a discarded result. AIR-M chooses partitions and checks scheduling obligations. AIR-L selects legal instructions and any runtime assistance. A no-return instruction is legal only if it retains all required effects, including acquire semantics when applicable. Keep `@seqcode` region and statement boundaries through final scheduling. A compiler memory fence alone cannot represent that whole contract.

Invalidate affected analyses when the descriptor, callee effects, aliases, target revision, mapping assumptions, arithmetic contract, progress assumptions or dispatch plan change. Reuse an unchanged semantic record across targets only while all dependencies still hold. See [verification and optimization reports](atomic-optimization.md#semantic-queries-and-reports).
