# Atomic objects and operations

[Design index](../../README.md#language-design-notes) · [Access and borrowing](access-modes.md) · [Ordering](memory-ordering.md) · [Waiting and progress](synchronization.md) · [Target support](../compiler/atomic-lowering.md)

**Design direction.** An atomic operation acts indivisibly on one eligible location among participants covered by its scope. AL specifies the operation, its result and the required ordering. ASC checks whether the target and actual storage can support that contract. All examples are design sketches. Names for intrinsics and profile extensions remain provisional.

## A ticket counter

Two workers reserve consecutive slots from a counter initialized before either worker starts. Assume a common device scope, two free slots and no other updates.

```text
var next: Atomic<u32> = 10u32

fn reserve() -> u32 {
    next.fetch_add(1u32, memory_order.relaxed, memory_scope.device)
}
```

One call gets 10 and the other gets 11. The counter ends at 12. The order between the workers is unspecified. The reservation alone cannot tell a consumer when either slot has been filled. Use a separate [publication protocol](memory-ordering.md#message-passing) for that handoff.

## Type and operation families

| Storage | Operations in the design | Availability |
| --- | --- | --- |
| `Atomic<bool>` | Load, store, exchange, CAS | Core family. No integer arithmetic or implicit truth conversion |
| `Atomic<i8>`, `Atomic<u8>`, `Atomic<i16>`, `Atomic<u16>`, `Atomic<i32>`, `Atomic<u32>`, `Atomic<i64>`, `Atomic<u64>` | Common operations and integer fetch operations | Core family, checked per width |
| `Atomic<isize>`, `Atomic<usize>` | Same integer operations | Preserve the size type and use its target width |
| `atomic_flag` | Test, test-and-set, clear, wait and notify | Dedicated flag with an explicit initial state |
| `Atomic<f32>`, `Atomic<f64>` | Common operations and floating fetch add/subtract | Device extensions. Check each operation and arithmetic contract |
| `Atomic<Int<128>>`, `Atomic<UInt<128>>` | Selected operations such as wide CAS | Target extensions under the [integer type rules](integer-types.md). Shorthand names `i128` and `u128` are provisional |
| `Atomic<rawptr<T>>` | Load, store, exchange, CAS on a supported address representation | Low-level extension. No implicit integer or pointer arithmetic |

The common operations are load, store, exchange and strong or weak compare-and-exchange (CAS). A core family gives an AL type vocabulary. Each implementation still needs a [legal strategy](../compiler/atomic-lowering.md#implementation-strategies) for the requested operation. Neither native instructions nor lock freedom follow from width.

Construction initializes the payload before publication. It does not define a general implicit conversion from `T` to `Atomic<T>`. Read and update a live object through its operations. Ordinary copying, assignment through a plain alias and concurrent construction or destruction are invalid. A pointer such as `ptr<Atomic<u32>, read_write>` designates an atomic object. A [temporary atomic view](access-modes.md#atomic-borrows) can operate on eligible existing storage without changing its declared layout.

The first design excludes `Atomic<ptr<T>>`. An address update cannot by itself maintain a safe pointer's bounds, provenance and loan. Loading an atomic raw address does not keep the pointee alive, prevent ABA or solve reclamation. Dereference and address reconstruction follow the [unsafe boundary](pointers.md#raw-addresses-and-foreign-storage). Multi-location CAS, general aggregate atomics, atomic handles and a stable atomic ABI remain outside the first profile. A single wide CAS still targets one location.

## Operation results

The table omits order and scope arguments. [Resolve and check them](memory-ordering.md#lexical-atomic-contracts) before lowering. Values have the exact payload type. A successful read-modify-write (RMW) observes the immediately preceding value in that location's modification order and contributes one modification, even when the bits stay the same.

| Operation | Result | Effect |
| --- | --- | --- |
| `load()` | `T` | Read |
| `store(value)` | `unit` | Write |
| `exchange(value)` | Previous `T` | Unconditional RMW |
| `compare_exchange_strong(expected, desired)` | `(T, bool)` | RMW on match, read on mismatch |
| `compare_exchange_weak(expected, desired)` | `(T, bool)` | Also permits a failed read on match |
| `fetch_add(x)`, `fetch_sub(x)` | Previous `T` | RMW with integer wrap or the floating contract |
| `fetch_and(x)`, `fetch_or(x)`, `fetch_xor(x)` | Previous `T` | Integer bitwise RMW |
| `fetch_min(x)`, `fetch_max(x)` | Previous `T` | Integer comparison uses the type's signedness |
| `flag.test()` | `bool` | Read current flag |
| `flag.atomic_test_set()` | Previous `bool` | Set true, even if already set |
| `flag.clear()` | `unit` | Store false |

For `var flag: atomic_flag = atomic_flag(false)`, two consecutive test-and-set calls return `false` then `true`. A clear makes the next test read `false` in the absence of other writers. See [spin locks](synchronization.md#spin-locks) and [waiting](synchronization.md#waiting-and-notification). Discarding a return value leaves the update and its ordering obligations intact.

## Compare and exchange

```text
fn increment(p: ptr<u32, atomic>) -> u32 {
    var old = p.load(memory_order.relaxed, memory_scope.device)
    while (true) {
        let next = add.wrap(old, 1u32)
        let (observed, exchanged) = p.compare_exchange_weak(
            old, next,
            memory_order.relaxed, memory_order.relaxed,
            memory_scope.device
        )
        if (exchanged) {
            return observed
        }
        old = observed
    }
}
```

The operand `expected` stays unchanged. The first result is the observed **old** value on either path. The Boolean records whether the update occurred. A retry recomputes the desired value from the new observation. A competing worker may change the value again before the next attempt. This retry loop supplies no per-worker completion bound.

| Current | Expected | Desired | Permitted result | Stored value after this attempt |
| --- | --- | --- | --- | --- |
| 10 | 10 | 20 | `(10, true)` | 20 |
| 12 | 10 | 20 | `(12, false)` | 12 |
| 10 | 10 | 20 | `(10, false)` on weak spurious failure only | 10 |
| 10 | 10 | 10 | `(10, true)` on strong CAS | 10, with a modification |

These cases assume no intervening writer. Testing `observed == expected` loses the weak failure case. The success and failure paths have [different legal orders](memory-ordering.md#legal-orders).

## Floating-point atomics

Load, store, exchange and CAS preserve payload bits. CAS compares the full defined floating representation including sign, signaling bit and NaN payload. The comparison performs no floating arithmetic and ignores no signed zero. These examples assume binary32 and strong CAS with no other writer.

| Stored bits | Expected bits | Exchange? |
| --- | --- | --- |
| `0x00000000` | `0x80000000` | No, positive and negative zero differ |
| `0x7fc00001` | `0x7fc00001` | Yes, matching quiet NaN payload |
| `0x7fc00001` | `0x7fc00002` | No, different payloads |

An arithmetic RMW computes with the observed value as the left operand. Apply the effective [arithmetic contract](arithmetic-contracts.md), including rounding, separate input/output subnormal handling, signed zero, NaNs, flags and exceptions. In a CAS implementation, failed speculative attempts must not leak extra arithmetic effects. Reject or choose a different implementation if observable traps or flags cannot be preserved. Atomic floating min/max need a separate extension specifying NaN selection and zero ties. There are no floating bitwise fetch operations.

**Reproducibility.** Start an `f32` sum at zero. Three workers add `16777216.0f32`, `1.0f32` and `-16777216.0f32` in that order under nearest-even rounding. The middle addition rounds back to 16777216, giving a final zero. Adding the two large values first gives one. Both serializations can satisfy `seq_cst`. A bitwise reproducibility requirement needs a specified reduction order or a reproducible algorithm. Finite decimal precision alone cannot restore associativity.

Decimal atomic arithmetic is deferred. A library can explore integer CAS on a specified decimal encoding only after the format defines valid bit patterns, arithmetic and conversion behavior. A [bitcast](conversions.md#scalar-bitcast) never authorizes an overlapping integer alias to a live floating object.
