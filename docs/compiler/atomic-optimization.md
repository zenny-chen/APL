# Verifying atomic optimizations

[Atomic lowering](atomic-lowering.md) · [Verification budgets](memory-verification.md#verification-budgets) · [Ordering](../language/memory-ordering.md) · [Access constraints](../language/access-modes.md#access-constraint-monotonicity)

**Compiler proposal.** ASC can reduce the cost of an atomic access when the resulting behavior satisfies its original contract. Keep the source operation visible to ASIL. Keep a reason, assumptions and scope for each transformation. The five opportunities below are independent and carry no claim of measured speedup.

## What must survive

Before transforming an operation, identify who can observe the object, its aliases and the effects of the operation on other objects. Include workers outside the current launch, host mappings, interrupts, foreign code, DMA and pending device leases. A missing alias fact is unknown. Check all of the following where applicable.

- Exact type, width, valid representation, permissions, initialization, lifetime and loan boundaries.
- Per-location observations, returned old values, both CAS results, failure behavior, ordering, reads-from, synchronization and SC constraints. Even a relaxed RMW may be observable through another participant's protocol.
- Arithmetic results, retries, exceptions, volatile effects, exact MMIO transactions, `@seqcode` boundaries and control flow.
- Required progress, participant sets, waiting, notification and legal target implementations for every path.

Use proof, a sound guard or the original legal operation. A mandatory guarantee with no legal implementation requires a diagnostic. A lower verification budget cannot waive it. If a profile explicitly permits unsafe assumptions, preserve their origin in the report.

## Five optimization opportunities

### 1. Thread-local atomic elimination

```text
fn local_count(x: u32) -> u32 {
    var count: Atomic<u32> = 0u32
    count.fetch_add(x, memory_order.relaxed, memory_scope.device)
    count.load(memory_order.relaxed, memory_scope.device)
}
```

For a profile admitting the source operations, a private, unobserved, non-escaping counter can disappear. The result is `x`. Check uses through captured pointers and asynchronous submission first. A volatile access or external observer defeats this proof. The full thread-local execution model is future work.

### 2. Disjoint access elimination

A one-dimensional dispatch applies one relaxed `fetch_add(1u32)` per invocation to an eligible initialized array. Let its byte address be `A(i) = B + i × S` with width W. Prove the index mapping is injective over **all** competing invocations, all footprints are valid, `S >= W > 0`, and arithmetic including conversion to `isize` cannot wrap. In common allocation coordinates, distinct footprints [A(i), A(i) + W) are then disjoint.

If no other access or synchronization effect requires atomicity, AIR can use a load, wrapping add and store, preserving the original value when used. The source pointer retains its atomic constraint. This proof gives the programmer no cast to ordinary access.

**Counterexample.** Two groups of eight both index by `invocation.local_id.x`. Starting from zeros, the original atomic program leaves 2 in each of the eight bins. Two ordinary loads of zero followed by stores of one can lose an update. A global index also fails when it is masked into too few bins or another concurrent launch aliases the same storage.

### 3. Atomic scope narrowing

A requested system scope can admit a device implementation when every relevant observer and synchronization edge is preserved. Apply the same obligation before considering device to workgroup, workgroup to subgroup, or removal of synchronization for a private value. Preserve the requested scope in ASIL and record the implementation scope separately. A host concurrently polling the flag or an external SC constraint can invalidate narrowing even if a kernel has a single writer.

### 4. Atomic aggregation

For a permitted active set of 32 lanes, each adding one to the same wrapping unsigned counter, a candidate implementation computes a total delta of 32 and performs one atomic reservation. If the old values are used, reconstruct the result for lane i in a legal serialization using the returned base plus the exclusive prefix sum of the preceding deltas. Use the original modular width.

For active lanes 0, 2 and 5 with deltas 2, 3 and 1 and a starting counter of 10, one legal order gives old values 10, 12 and 15 and a final value of 16. Do not use physical lane ID as the rank in a sparse mask. Check control dependence, participation, possible external observations of intermediate values, legal serialization, ordering and progress. Do not aggregate exact-count volatile operations. Floating regrouping needs separate arithmetic permission and evidence. The detailed subgroup algorithm and target instructions remain deferred.

### 5. Atomic loop versioning

When disjointness depends on actual arguments, select a verified fast version or the original atomic version at a boundary shared by all competing workers.

```text
if (plan.proves_disjoint_accesses()) {
    dispatch(update_disjoint)
}
else {
    dispatch(update_atomic)
}
```

The guard must include all relevant mappings, participants and concurrent uses. Keep leases and assumptions stable for the whole operation. Independently branching workers cannot mix ordinary and atomic accesses to the same bytes. If the facts expire, invalidate the plan before reuse. Neither version may skip a required [dispatch progress check](../language/synchronization.md#three-levels-for-future-gpu-and-npu-lowering).

## Semantic queries and reports

```text
semantic.get_atomic_contract("F1024")
semantic.get_alias_analysis("F1024")
semantic.get_escape_analysis("F1024")
semantic.get_optimization_report("F1024")
semantic.get_proof_obligations("F1024")
```

Return operation IDs, revision, effective fields and their origins, consumed facts, evidence, guards and remaining obligations. A human code review and an IDE agent should be able to distinguish an applied proof, a guarded specialization and a rejected optimization. These sample records describe different sites in an independent example.

```json
{
  "revision": 43,
  "sites": [
    {
      "site": "E17",
      "requested": {"op": "fetch_add", "order": "relaxed", "scope": "device"},
      "transformation": "atomic_elimination",
      "decision": "applied",
      "evidence": ["unique_global_index", "no_other_observers", "no_sync_dependency"],
      "guard": null,
      "lowering": ["load", "add.wrap", "store"]
    },
    {
      "site": "E21",
      "transformation": "atomic_elimination",
      "decision": "rejected",
      "reason": "possible_alias",
      "resource": "visibility_history_buffer",
      "lowering": ["atomic.fetch_add"]
    }
  ]
}
```

## Regression cases for ASC

| Change one fact | Expected response |
| --- | --- |
| Discard `exchanged` in a weak CAS retry | Reject a rewrite that infers success from equal bits |
| Change the flag in [message passing](../language/memory-ordering.md#message-passing) from release/acquire to relaxed | Remove the proof that the payload must be 42 |
| Replace an explicit order with an illegal inherited one | Point to the use and the responsible field in the descriptor |
| Move the [64-bit access](../language/access-modes.md#mixed-width-reborrowing) before the child's final overlapping access | Reject and report both spans |
| Add volatile to an otherwise private counter | Preserve each required transaction even when its returned value is dead |
| Substitute global for shared floating atomics | Recheck subnormal behavior and arithmetic flags |
| Change a waiter's queue or the resident resource budget | Recheck producer progress and admission |
| Change a silicon revision or make the lock callable in user mode | Revalidate all mandatory workarounds and privilege assumptions |
