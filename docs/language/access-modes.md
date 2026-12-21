# Atomic and volatile access through pointers

[Bounded pointers](pointers.md) · [Ownership](ownership.md) · [Atomic operations](atomic-operations.md) · [Volatile and MMIO](volatile-and-mmio.md) · [Target queries](../compiler/atomic-lowering.md)

**Design direction.** A declared object can require a particular access discipline for its lifetime. A view can impose additional constraints during a loan. Both use the same operations and permission checks.

## Storage and view types

| Form | What it designates |
| --- | --- |
| `Atomic<T>` | An object requiring atomic operations |
| `ptr<Atomic<u32>, read_write>` | A bounded route to a declared atomic object. Use its atomic operations |
| `ptr<u32, atomic>` | A borrowed atomic view of eligible storage with a `u32` payload |
| `Volatile<T>` | An object whose executed accesses must preserve volatile effects |
| `ptr<u32, volatile>` | A borrowed volatile view |
| `ptr<u32, atomic_volatile>` | One view requiring both sets of guarantees |

The combination exists only on the pointer. Reject `Atomic<Volatile<T>>`, `Volatile<Atomic<T>>`, `Atomic<Atomic<T>>` and `Volatile<Volatile<T>>`. The declared object and its payload need not have identical ABI layout. Access the typed payload through an authorized projection. Reinterpreting wrapper bytes as a plain `T` would bypass the discipline.

In `ptr<T, Access, Space, Exclusivity>` the compact access spelling encodes separate read, write, atomic and volatile fields. Keep address space, sharing policy, ownership, initialization and lifetime separate.

| Required mode | Read only | Write only | Read and write |
| --- | --- | --- | --- |
| Ordinary | `read` | `write` | `read_write` |
| Atomic | `atomic_read` | `atomic_write` | `atomic` |
| Volatile | `volatile_read` | `volatile_write` | `volatile` |
| Both | `atomic_volatile_read` | `atomic_volatile_write` | `atomic_volatile` |

A read-only route supports a legal load. A write-only route supports a legal store. An RMW requires both permissions even if the old result is unused. A `let` binding freezes the pointer binding. The access fields govern the pointee. For nested pointers, check each level independently. Reading an atomic pointer slot cannot grant atomic access to what the stored address designates.

## Access Constraint Monotonicity

For a derived pointer Q from P, let R be the authorized byte interval in common storage coordinates, Pm the set of permissions, L the loan lifetime and C the set of mandatory access constraints. Ordinary derivation must satisfy all four relations.

```text
R(Q)  ⊆ R(P)
Pm(Q) ⊆ Pm(P)
L(Q)  ⊆ L(P)
C(Q)  ⊇ C(P)
```

Preserve provenance, mapping validity, storage identity and sharing restrictions. Keep the address space unless using a checked [address-space conversion](memory-domains.md#address-space-conversion). Recheck type access, representation, effective alignment, initialization and target capabilities. The constraint set includes the requirement to access atomically or with volatile effects. The width can change only through a valid new partition as described below.

| Source | Request | Outcome |
| --- | --- | --- |
| Ordinary | `as_atomic()` or `as_volatile()` | Establish a compatible loan with the requested additional constraint |
| Atomic | `as_volatile()` | Keep atomicity and add volatile effects |
| Volatile | `as_atomic()` | Keep volatility and verify atomic capability and borrowing |
| Atomic or volatile | Cast to ordinary | Reject loss of constraint |
| Both | Drop either requirement | Reject |
| Any read-only path | Request write or RMW permission | Reject |

```text
var count: Atomic<u32> = 0u32
var status: Volatile<u32> = 0u32

let a: ptr<u32, atomic_volatile> = count.as_volatile()
let b: ptr<u32, atomic_volatile> = status.as_atomic()
```

These declarations assume writable objects, valid mappings and support for the combined access. A read-only borrow can produce at most the corresponding read-only variant. In particular, `buffer.as_ptr()` cannot lead to a writable atomic view through a cast. Start with an owner granting mutation or an appropriate mutable borrow. A fresh borrow of ordinary storage can resume ordinary access after the constrained loans and device leases end. A wrapper's lifetime requirement remains.

## Atomic borrows

An atomic borrow establishes the accessible byte region, atomic unit boundaries, permitted operations and compatible observers for a period of time. Check aliases in the same allocation, including aliases through other mappings.

| Existing live loan on the same bytes | New ordinary read | New exclusive write | New atomic loan |
| --- | --- | --- | --- |
| Ordinary shared read | Compatible | Reject | Reject |
| Exclusive write | Reject | Reject | Reject |
| Atomic | Reject | Reject | Compatible only with matching access contracts |

This table covers independent simultaneous loans. A parent can instead delegate authority through a reborrow and suspend incompatible uses. Multiple atomic routes may share compatible units, with read/write rights checked separately. Check common atomicity domain, observation scope, representation, width, volatility and mapping. Unordered conflicting ordinary accesses remain illegal. Adding volatile to an ordinary route does not resolve a conflict.

For an asynchronous consumer, retain its [lease](memory-domains.md#asynchronous-leases) through the final relevant access. Dropping a local pointer or returning from submission cannot restart ordinary host access. Establish completion, ordering, visibility and any required cache maintenance before reusing the region.

## Mixed-width reborrowing

Consider a renderer with 1024 initialized `u64` visibility entries. Earlier readers have finished. During shading only entries 100 through 199 need independent 32-bit updates. Assume an eligible ordinary buffer, exact native layouts of eight and four bytes, valid representations, a common mapping and supported atomic operations.

```text
let p: ptr<u64, atomic> = visibility_buffer.as_atomic()
{
    let q: ptr<u32, atomic> = p.offset(100sz).cast<u32>(0sz, 200sz)
    p.offset(50sz).fetch_add(1u64, memory_order.relaxed, memory_scope.device)
    q.offset(40sz).fetch_or(1u32, memory_order.relaxed, memory_scope.device)
}
p.offset(120sz).fetch_add(1u64, memory_order.relaxed, memory_scope.device)
```

Here the reborrow is synchronous and there are no other active users of the affected bytes. Destination bounds count `u32` elements. The narrowed interval starts at 100 × 8 and covers 200 × 4 bytes. At the child's initial cursor `q.bytebnd()` is `(0, 800)` and `q.elembnd()` is `(0, 200)`.

| Allocation-relative bytes | While the child is live |
| --- | --- |
| [0, 800) | Parent 64-bit accesses remain eligible |
| [800, 1600) | Child 32-bit partition, conflicting parent and sibling accesses suspended |
| [1600, 8192) | Parent 64-bit accesses remain eligible |

For a negative test, insert the final `p.offset(120sz)` operation immediately **before** the last use of `q`. Its footprint [960, 968) overlaps the child and its [960, 964) update. Reject it even with `seq_cst`. Report both byte ranges, source widths, loan origin and last conflicting use. Test indices 99 and 200 as accepted boundary neighbors. A worker that still holds an overlapping 64-bit route can prevent creation of the child in the first place.

Use checked [cast bounds](pointers.md#narrowing-and-reinterpretation). A narrowed borrow always retains the atomic constraint. Check the new partition's alignment, effective address, byte order, storage validity and operation support. Two independent 32-bit updates cannot promise one indivisible 64-bit snapshot. A word at the lower address need not be the low numerical half. If only the narrow operation exists, take the permitted representation view from ordinary mutable storage before creating the atomic loan. An unsupported wide atomic view cannot serve as an intermediate.

The portable profile excludes simultaneous conflicting, partially overlapping atomic widths. A future `target.supports_mixed_width_atomic<u32, u64>(address_space.global, memory_scope.device)` extension would also need to specify legal operation pairs, ordering, overlap and coherence. [PTX mixed-size rules](https://docs.nvidia.com/cuda/parallel-thread-execution/index.html#memory-consistency-model) illustrate why an RMW guarantee alone cannot settle the entire model. Separately check [maintenance footprints](memory-domains.md#maintenance-granularity) and [arbitration granularity](../compiler/atomic-lowering.md#alignment-and-granularity).
