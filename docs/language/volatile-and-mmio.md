# Volatile access, MMIO and critical sections

[Access constraints](access-modes.md) · [Memory ordering](memory-ordering.md) · [Progress](synchronization.md) · [Target profiles](../compiler/atomic-lowering.md)

**Design direction.** Specify which accesses must happen, how a device interprets them and which agents can interfere. Each question needs its own evidence. A register that consumes a FIFO entry on read makes the difference observable.

## Volatile access

```text
let first = status.load()
let second = status.load()
control.store(1u32)
control.store(1u32)
control.store(0u32)
```

Given `status: ptr<u32, volatile_read>` and `control: ptr<u32, volatile_write>` with exact-width access, require two reads and three writes on this path in that order. Even an unused read can acknowledge a device event. A loop must re-read the status on each executed evaluation.

```text
while ((status.load() & READY_MASK) == 0u32) {
    spin_hint()
}
```

Here `READY_MASK` has type `u32`. Require a repeatable status register and a progress argument for the producer. Polling a read-to-clear register could lose events.

| Contract | What ASC must preserve | What still needs a separate guarantee |
| --- | --- | --- |
| Volatile | Executed accesses, multiplicity and order relative to other volatile accesses in this invocation | Atomicity, communication, ordering with ordinary memory |
| Atomic | Atomic observation and update with the requested order and scope | Device register semantics and exact access count |
| `@seqcode` | Ordered statement scheduling and region boundaries | Hardware execution, completion and retention of unused pure calculations |
| MMIO | Device access protocol, exact transaction requirements and mapping | Inter-agent exclusion and any required external handoff |

For a required access, reject dead-store elimination, redundant-load reuse, hoisting out of loops, speculative insertion on untaken paths and merging or splitting that changes the contract. Folding addresses, removing unreachable branches and optimizing independent arithmetic remain valid. Vectorization must preserve active lanes, count, width and order. A compiler cannot replace two exact 16-bit stores with one 32-bit write or decompose one exact word read into four byte reads. Reject an unsupported access. [LLVM volatile](https://llvm.org/docs/LangRef.html#volatile-memory-accesses) is a useful backend reference. Validate the selected machine operations and mapping as well.

Volatile alone cannot exclude another writer, repair a data race, flush a cache or suppress processor speculation. A combined [`atomic_volatile` view](access-modes.md#access-constraint-monotonicity) requires both sets of evidence. A retry loop may perform extra device reads. Reject such an implementation where those reads are observable. An unused result can disappear while its required transaction remains.

## Register protocols

A proposed `MMIO<T, Behavior>` describes a register bound by the target to a validated address, width, alignment, byte order, device mapping and privilege level. A register description can generate typed AL bindings, reserved-bit masks, offsets and permitted operations. Verify those bindings against the hardware revision and layout. An ordinary AL structure does not guarantee register offsets.

| Behavior | Legal action | Reject this access or transformation |
| --- | --- | --- |
| `read_only` | Read | Store |
| `write_only` | Write | Read, including an implicit read for RMW |
| `read_write` | Read or write | Unspecified hardware RMW |
| `read_clear` | Read once and acknowledge the specified state | Duplicate or speculative read |
| `write_one_clear` | Write the selected mask with `clear(mask)` | Read, OR and write back unrelated pending bits |
| `write_one_set` | Write the selected mask with `set(mask)` | Unapproved read-modify-write |
| `fifo_read` | Consume exactly one entry per successful read | Prefetch, repeated or widened read |
| `fifo_write` | Enqueue one entry per write | Coalescing equal values |

```text
struct DmaRegisters {
    control: MMIO<u32, read_write>
    status: MMIO<u32, read_only>
    irq_status: MMIO<u32, write_one_clear>
    fifo: MMIO<u32, fifo_read>
}

dma.irq_status.clear(IRQ_DONE)
```

With pending bits `0b11` and `IRQ_DONE = 1u32`, the requested bus write is 1. With no concurrent changes, bit 1 stays pending. A read/OR/write sequence could send 3 and clear both. Reject `dma.irq_status |= IRQ_DONE`. An atomic instruction on RAM offers no general authorization to issue it against a peripheral.

## Publishing a descriptor

```text
@seqcode {
    descriptor.update()
    descriptor.flush()
    device_io_fence(memory_order.release)
    doorbell.write(1u32)
}
```

This illustrative non-coherent profile requires a flush covering the descriptor, a device-specific I/O release ordering the completed writeback before the MMIO write and a valid doorbell binding. Check [maintenance bounds](memory-domains.md#maintenance-granularity). If the flush is asynchronous, supply the required completion dependency. A posted write may require a device-specific completion procedure. Never invent a readback from a side-effecting register. Retain the descriptor lease until the device is finished.

## Critical sections

```text
@critical(local_irq) {
    update_queue()
    if (empty()) {
        return
    }
    update_counter()
}
```

Use local interrupt masking only where the protected accesses are confined to the current execution context and the covered local interrupt handlers. Establish privilege and account for migration and preemption. This protection does not cover other cores, unmasked interrupts, NMI, DMA or other devices. On a single core with only the covered ISR as a competitor, ordinary shared state can be updated inside this region when every access follows the exclusion protocol. The volatile requirements of external storage continue to apply.

Save the previous mask, disable the covered sources, keep protected effects inside the region and restore **exactly** the saved state on every permitted exit. Nested regions restore the enclosing mask. Handle early return, loop exits and any supported unwinding path. Reject an exit mechanism if restoration cannot be guaranteed. A profile may support `@critical(lock, irq_mask = DMA_INTERRUPTS)` for selected sources.

```text
@critical(lock, irq_save) {
    update_shared_queue()
}
```

For a cross-core lock also used by a local interrupt handler, mask the relevant local interrupts **before** acquiring the lock. Acquire with the required scope and ordering. Release the lock before restoring the saved interrupt state. The reverse entry order lets a local ISR preempt the lock owner and spin forever waiting for that owner. All competing agents must follow a compatible protocol. See the [kernel locking example](https://docs.kernel.org/locking/spinlocks.html).

Track effects such as `may_block`, `may_suspend` and `requires_interrupt_progress` through calls. Reject waiting for an event whose only producer is masked, and disallow unsupported blocking or suspension in an IRQ critical section. No amount of spinning fixes an excluded producer. Lock acquisition itself needs a viable owner and scheduling argument. General exception and real-time latency policies remain profile work.

## Hardware regression examples

The [ADSP-BF561 silicon anomaly list](https://www.analog.com/media/en/dsp-documentation/integrated-circuit-anomalies/ADSP-BF561_anomaly.pdf) illustrates three independent checks. These are target examples, separate from the portable language rules.

| Anomaly | What the backend must consider |
| --- | --- |
| `05000477` | Interrupted `TESTSET` can make a thread wait on a lock it took without recognizing success. Affected revisions require the documented uninterruptible sequence, including saved mask restoration. User mode and nonmaskable events constrain the remedy |
| `05000412` | With the documented combination of L2 and external writeback traffic, check placement, cache policy and the full synchronization workaround, including address translation readiness |
| `05000416` | A speculative external FIFO fetch can consume an entry that execution later discards. Even interrupt masking alone may leave an exception path |

ASC must check applicable revision, placement and runtime conditions together. A backend unable to honor an exact transaction or required workaround must select a supported alternative or diagnose it. See [silicon errata](../compiler/atomic-lowering.md#silicon-errata).
