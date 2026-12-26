# Synchronization, waiting and forward progress

[Design index](../../README.md#language-design-notes) · [Ordering and scopes](memory-ordering.md) · [SPMD](spmd.md) · [Device leases](memory-domains.md#asynchronous-leases) · [Target profiles](../compiler/atomic-lowering.md)

**Design direction.** Specify who must arrive, which memory effects must be visible and what lets the producer run. A correct ordering argument can coexist with a permanent wait.

## Fences and barriers

| Form | Participants that must arrive | Memory effect |
| --- | --- | --- |
| `compiler_fence()` | Caller only | Compiler constraint on memory motion |
| `memory_fence(order, scope, spaces)` | Caller only | Order covered accesses under a [synchronization protocol](memory-ordering.md#memory-fences) |
| `barrier()` | All required workgroup participants | Execution rendezvous only |
| `barrier(order, scope, spaces)` | Same workgroup participants | Attach the requested fence semantics for the selected memory |

For the portable shared-memory handoff below use `acq_rel`. Release covered effects before arrival, rendezvous, then acquire the covered effects from the group's participants before proceeding. The requested scope must cover the communicating peers. Even `memory_scope.device` leaves the participant set at one workgroup. A wider scope cannot create a grid barrier. The spelling for multiple spaces, such as `[address_space.shared, address_space.global]`, and additional fence combinations remain proposals.

```text
# One complete group of eight with eight initialized input values.
let i = invocation.local_id.x
tile[i] = input[i]
barrier(memory_order.acq_rel, memory_scope.workgroup, address_space.shared)
output[i] = tile[(i + 1usz) % 8usz]
```

Assume disjoint input and output, shared `tile`, `usize` indices and one writer per slot. Inputs 0 through 7 give outputs 1 through 7 followed by 0. A bare `barrier()` cannot justify these cross-invocation reads. Replacing it with only a fence removes the rendezvous.

### Uniformity

All required participants must execute the same dynamic instances in the same order. Check divergent branches, loop trip counts, early exits, exceptions and transitive calls. A subgroup active mask alone cannot establish workgroup participation.

```text
# Error for a 64-member group.
if (invocation.local_id.x < 16usz) {
    stage()
    barrier()
}
```

Guard the computation, provide valid values for any padded slots that may be read and move the barrier to a uniform path. ASC can use predication or phase splitting only with evidence of equivalent effects and matching participation. Predicating a subset's memory writes does not prove that all peers will arrive. Reject proven divergence. If uniformity is unresolved, require a checked contract, a verified transformation or a diagnostic. Named, split-phase and cluster barriers are future work.

## Waiting and notification

| Operation | Purpose | What it cannot assume |
| --- | --- | --- |
| `spin_hint() -> unit` | Tell hardware the invocation is polling | Ordering, a fixed delay, slot release, OS entry, fairness or peer progress |
| `thread.yield()` | Request a scheduling opportunity through a supported runtime | That another thread runs or that memory is published |
| `a.wait(old, order, scope)` | Wait for a qualifying observation different from `old` | Notification alone implies a new value |
| `a.notify_one()` | Wake one eligible waiter if present | Persistent credit or a particular waiter |
| `a.notify_all()` | Wake all eligible waiters | Publication of preceding writes by itself |

The same waiting interface applies to `atomic_flag`. Require an eligible waitable location and compatible participants. Test, wait and notify support can differ from atomic RMW support. Do not assume a device register is safe to poll or that an external device supplies notifications. A hint may become a no-op. Candidate mappings include [x86 PAUSE](https://www.intel.com/content/dam/www/public/us/en/documents/manuals/64-ia-32-architectures-software-developer-vol-2b-manual.pdf#page=231), [Arm YIELD](https://developer.arm.com/community/arm-community-blogs/b/architectures-and-processors-blog/posts/multi-threaded-applications-arm) and [RISC-V Zihintpause](https://docs.riscv.org/reference/isa/unpriv/zihintpause.html).

**Proposed value-wait protocol.** Check the atomic value before parking. Couple registration and rechecking so that a change followed by notification in the check-to-park window cannot strand the waiter on the old value. Recheck after an internal spurious wake. Return normally only after observing a different value with a legal load order. A change away and back (ABA) can go unobserved. Use a generation counter with a wrap policy or a queue when every transition matters. The [C++ wait model](https://eel.is/c++draft/atomics.wait) illustrates the transient-value problem. Exact waiter eligibility, value representation for extensions, timeouts and cancellation remain to be specified.

### Adaptive waiting

Assume `ready` is an `Atomic<bool>` initialized to false in a supported common system domain. The producer publishes an initialized payload once and keeps it live.

```text
# Producer
ready.store(true, memory_order.release, memory_scope.system)
ready.notify_all()
```

```text
# Consumer
var spins = 0u32
while (!ready.load(memory_order.acquire, memory_scope.system)) {
    if (spins < 64u32) {
        spin_hint()
        spins = spins + 1u32
    }
    else {
        ready.wait(false, memory_order.acquire, memory_scope.system)
    }
}
consume_payload()
```

The release/acquire handoff publishes the data. Notification lets a parked consumer recheck. The spin count is a library policy example. A profile without a parking primitive needs a legal alternative with suitable progress or a diagnostic.

## Spin locks

For eligible CPU threads in a system domain, initialize `var lock: atomic_flag = atomic_flag(false)` before sharing. A test-and-set loop tries the RMW on every attempt.

```text
while (lock.atomic_test_set(memory_order.acquire, memory_scope.system)) {
    spin_hint()
}
```

A test-and-test-and-set loop polls with reads between attempts when the target supports compatible flag tests.

```text
fn acquire() -> unit {
    while (lock.atomic_test_set(memory_order.acquire, memory_scope.system)) {
        while (lock.test(memory_order.relaxed, memory_scope.system)) {
            spin_hint()
        }
    }
}

fn release() -> unit {
    lock.clear(memory_order.release, memory_scope.system)
}
```

False from test-and-set means this caller acquired the lock. The inner test grants no ownership. TTAS can reduce competing RMW requests. Neither loop promises fairness or makes the lock-free property of a primitive apply to the whole lock. Protect against [local ISR re-entry](volatile-and-mmio.md#critical-sections) when relevant.

## Cross-device synchronization

For a task dependency, let device 0 record completion after producing the data and enqueue a wait in the consumer queue before device 1 uses it.

```text
let produced = gpu0.submit(producer)
gpu1.queue.wait(produced)
let consumed = gpu1.submit(consumer)
consumed.wait()
```

Assume submission on the indicated queues, a supported event dependency and resources already mapped or transferred through a compatible path. The queue wait orders subsequent work. It need not block the host. Preserve all [leases and visibility obligations](memory-domains.md#asynchronous-leases) through the last consumer, including failure paths. A [staged input release](escape.md#staged-completion) covers only the specified regions and operation. An event alone cannot make an unmapped pointer usable or replace required transfers, flushes or invalidations. [CUDA multi-GPU events](https://docs.nvidia.com/cuda/cuda-programming-guide/03-advanced/multi-gpu-systems.html) provide a reference design.

For concurrent fine-grained communication, check `memory_scope.system` on both sides and validate each route to the actual resource. Check addressability, alias identity, coherence, common atomicity, ordering and maintenance separately. Peer reads alone cannot authorize a peer RMW. If a peer protocol fails these checks, an explicitly permitted staged algorithm can use copies and events. Never silently compile a system atomic as a device atomic.

## Forward progress

| Property | Obligation |
| --- | --- |
| Wait-free | Each participating operation completes in a bounded number of its own steps under the stated assumptions |
| Lock-free | With continued steps under contention the system as a whole makes progress. An individual operation can starve |
| Obstruction-free | A pending operation completes given enough steps in isolation |
| Blocking | Completion can depend on a particular owner, external event or wakeup |
| Execution progress | The execution environment supplies opportunities for specified participants to take steps |

An atomic update's implementation strategy and a producer's opportunity to run are separate facts. A retrying CAS loop can be lock-free without a per-worker bound. A lock-free load in a wait loop says nothing about whether the producer will ever run.

### Three levels for future GPU and NPU lowering

**Recorded design direction.** Keep these levels composable. A backend may refine each level or combine evidence across them. The following names are sketches, with detailed GPU and NPU lowering deliberately deferred.

| Level | Question | Candidate evidence |
| --- | --- | --- |
| Target capability | Which progress mechanisms and domains can the device, scheduler and runtime support? | `target.supports_concurrent_progress(execution_scope.workgroup)`, preemption and cooperative scheduling features |
| Kernel requirement | Which peers must actually make progress for correctness? | `@requires_progress(concurrent_workgroups)`, waits, barrier participants, producer dependencies |
| Dispatch guarantee | Can this launch satisfy that requirement under the selected schedule and resources? | Runtime admission using group count, register use, local memory, residency, scheduling guarantees and reservations |

**Counterexample.** Two resident slots contain waiting groups A and B. Each polls a flag with acquire loads. Only queued group C can publish the awaited value. With no preemption or slot release, C cannot start. The device can execute two groups concurrently and every memory access can be legal. Increasing the memory order or adding `spin_hint()` leaves the cycle intact.

Check admission before dependent work starts. If the requirement cannot be established, choose an authorized fallback such as splitting producer and consumer into ordered dispatches, or reject the launch. A transient occupancy sample is inadequate. The guarantee must cover the relevant lifetime. Also check waiting on a divergent peer, a masked ISR and cyclic dependencies between queues.

Future profile work includes the exact progress domains within and between groups, fairness and preemption assumptions, resource accounting, subgroup behavior, thread-local execution, cooperative launch rules and accelerator-specific wait implementations. No universal residency equation or device instruction mapping is implied.
