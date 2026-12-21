# Memory ordering and scopes

[Design index](../../README.md#language-design-notes) · [Atomic operations](atomic-operations.md) · [Attributes](attributes.md) · [Barriers and progress](synchronization.md) · [Compiler checks](../compiler/atomic-lowering.md)

**Design direction.** Give each atomic access an explicit compile-time order and a scope covering the participants that rely on it. This note fixes the portable rules and example outcomes discussed so far. It leaves a full axiomatic model, including cross-scope sequential consistency, for a separate review.

## Legal orders

| Order | On the relevant operation |
| --- | --- |
| `relaxed` | Preserve per-location atomicity and coherence. No independent publication edge |
| `acquire` | A qualifying read can import effects published by a release for subsequent use |
| `release` | Publish prior effects to a qualifying acquiring observer |
| `acq_rel` | Combine the read and write directions on an RMW or both sides of a fence |
| `seq_cst` | Apply the relevant acquire and/or release semantics and participate in the SC total order |

| Operation | `relaxed` | `acquire` | `release` | `acq_rel` | `seq_cst` |
| --- | :---: | :---: | :---: | :---: | :---: |
| Load, flag test, wait observation | yes | yes | — | — | yes |
| Store, flag clear | yes | — | yes | — | yes |
| Exchange, fetch, test-and-set, successful CAS | yes | yes | yes | yes | yes |
| Failed CAS | yes | yes | — | — | yes |
| Memory fence | — | yes | yes | yes | yes |

A failed CAS performs only a read. The proposed first AL profile uses a conservative pair rule, identical for strong and weak CAS. The implementation must validate the two effective orders together.

| Success | Allowed failure orders |
| --- | --- |
| `relaxed` | `relaxed` |
| `acquire` | `relaxed`, `acquire` |
| `release` | `relaxed` |
| `acq_rel` | `relaxed`, `acquire` |
| `seq_cst` | `relaxed`, `acquire`, `seq_cst` |

Reject a release load, an acquire store, a relaxed memory fence, or a release-success / acquire-failure pair. Reject a runtime order in a position requiring a compile-time value. The five orders are exhaustive. Dependency-only `consume` is excluded. [`@seqcode`](#compiler-ordering) has a separate compiler contract.

## Lexical atomic contracts

Every ordered operation must obtain its order from explicit arguments or an explicit source attribute. There is no implicit language or build default for order. An atomic initializer, a notification and an execution-only barrier do not request an order. The examples supply scope explicitly or via a descriptor. If no unique domain follows from the program and profile, require an explicit scope. The general scope-default policy remains open.

Resolve each field separately, highest priority first.

1. Explicit operation argument.
2. Nearest applicable executable block, then enclosing executable blocks.
3. The function's source settings.
4. Enclosing declaration groups, innermost first.
5. The source file's `@file(...)`.

Use the [attribute rules](attributes.md#inheritance-and-precedence) for visibility, definition-site inheritance, duplicate fields and restoration on exit. Never use the caller's settings to reinterpret a callee after inlining. Validate the resolved value at its operation. Report a missing or illegal field and the source of the inherited setting. Never silently weaken, strengthen or repair the source contract.

```text
@file(atomic_order(relaxed))

module renderer.visibility

define VISIBILITY_ATOMICS = atomic_contract(
    load = acquire,
    store = release,
    rmw = acq_rel,
    cas_success = acq_rel,
    cas_failure = acquire,
    scope = device
)

@VISIBILITY_ATOMICS
fn reserve(p: ptr<u32, atomic>) -> u32 {
    let before = p.load()                         # acquire, device
    let slot = @atomic_order(relaxed) {
        p.fetch_add(1u32)                         # relaxed, device
    }
    let after = p.load(memory_order.seq_cst)      # seq_cst, device
    slot
}
```

`atomic_order(x)` supplies a uniform order to applicable order fields. Check only the fields used by a given operation. With `@file(atomic_order(release))` a bare load in an otherwise unannotated function fails. A CAS inheriting uniform `acq_rel` still needs a legal failure override. A descriptor can instead supply independent fields, as above. It stores only explicitly named fields. Whether to also support an explicit `@atomic(VISIBILITY_ATOMICS)` spelling remains open. Flag tests and wait observations use the load field, clear uses store and test-and-set uses RMW. Spell out fence parameters in these sketches.

## Relations and scope

| Relation | What a reader can infer |
| --- | --- |
| Sequenced-before (sb) | The invocation's required source order, including the ordering of successive statements |
| Modification order (mo) | A total order on modifications of one atomic location within its common atomicity domain, including its initialization |
| Reads-from (rf) | The specific write supplying a read's value. Two writes of equal bits still have distinct identities |
| Synchronizes-with (sw) | A qualifying release/acquire communication, fence pattern or other specified synchronization edge |
| Happens-before (hb) | Transitive closure of sb and sw, including specified launch, completion and synchronization edges |
| SC order | A single total order over `seq_cst` operations and fences in a common SC domain, respecting required hb and per-location constraints |

For the portable examples, require an acyclic hb, per-location modification order consistent with hb, and coherent observations. A read cannot skip back behind an hb-preceding write or behind a modification already observed by an hb-preceding read. An RMW reads its immediate mo predecessor. A read cannot take its value from an hb-later write. For all-SC accesses in one domain, a load observes the latest preceding modification in SC order, or initialization if there is none. Weaker operations do not all join this order.

Unordered conflicting ordinary accesses to overlapping storage, with at least one writer, require protection. Reject unprotected races in safe AL. Atomic participants also need [compatible locations, widths and loans](access-modes.md#mixed-width-reborrowing). A relaxed RMW still participates in mo. Atomicity alone cannot publish unrelated data.

| `memory_scope` | Relevant participants |
| --- | --- |
| `subgroup` | A common logical subgroup |
| `workgroup` | A common workgroup |
| `device` | Participants on one device |
| `system` | Supported system participants sharing the actual atomicity domain |

Each operation's scope must include the other participant. The scopes need not have identical labels. Workgroup release in group A and device acquire in group B fail this test. So do device-only accesses across GPUs. Check the resource, alias mapping, cache path, width and operation as well. Scope does not grant addressability or select which storage spaces a fence orders. Cluster and device-group scopes are future extensions.

## Message passing

Assume two atomic objects initialized to `0u32` and `false` before dispatch, one producer, one consumer, no reuse, no other writes, compatible storage and a common device. The example assumes ordinary atomic objects, without volatile effects. The consumer samples once.

```text
# Producer
data.store(42u32, memory_order.relaxed, memory_scope.device)
ready.store(true, memory_order.release, memory_scope.device)
```

```text
# Consumer
if (ready.load(memory_order.acquire, memory_scope.device)) {
    let x = data.load(memory_order.relaxed, memory_scope.device)
    use(x)
}
```

If the acquire reads the producer's release, the path is `store(data) sb store(ready) sw load(ready) sb load(data)`. The consumer must see 42. Reading false makes no promise of progress.

| Change to the example | Can the consumer see true and then zero? |
| --- | --- |
| Keep the release and acquire | No |
| Make both flag operations relaxed | Yes, the model permits the outcome |
| Also insert compiler fences on both sides of the flag handoff | Still permitted |
| Use the paired memory fences below with a matching reads-from edge | No |

The payload is deliberately atomic. Substituting a plain payload without a valid handoff can introduce a race, so the relaxed case would no longer be a valid stale-value test. For reuse, a Boolean with the same value each cycle cannot identify the publishing write. Use a suitable generation and ownership protocol.

## Store buffering

As a second litmus test, initialize atomic `x` and `y` to zero. Two workers share a device scope. Use the same explicit order `ORDER` on all four operations.

| Worker A | Worker B |
| --- | --- |
| `x.store(1u32, ORDER, memory_scope.device)` | `y.store(1u32, ORDER, memory_scope.device)` |
| `a = y.load(ORDER, memory_scope.device)` | `b = x.load(ORDER, memory_scope.device)` |

With `ORDER = memory_order.relaxed` the outcome `(a, b) = (0, 0)` is permitted. With `ORDER = memory_order.seq_cst` it is forbidden. Both loads reading zero would require each load to precede the other worker's store in the common SC order. Together with each worker's store-before-load edge that forms a cycle. Using release stores and acquire loads alone still permits both zeros because neither read observes the other worker's release.

## Memory fences

`memory_fence(order, scope, spaces)` orders covered accesses in the calling invocation and can participate in synchronization. It never waits for peers to arrive. The optional storage selector must cover the accesses being ordered. These examples assume both objects in global memory.

```text
# Producer
data.store(42u32, memory_order.relaxed, memory_scope.device)
memory_fence(memory_order.release, memory_scope.device, address_space.global)
ready.store(true, memory_order.relaxed, memory_scope.device)
```

```text
# Consumer
if (ready.load(memory_order.relaxed, memory_scope.device)) {
    memory_fence(memory_order.acquire, memory_scope.device, address_space.global)
    use(data.load(memory_order.relaxed, memory_scope.device))
}
```

The release fence precedes the publishing store, the observing load reads from that store, and the acquire fence follows that load. The same direct handoff permits a release store paired with a relaxed load followed by an acquire fence, or a release fence followed by a relaxed store paired with an acquire load. A pair of isolated fences supplies no communication. [Mapping and cache maintenance](memory-domains.md#asynchronous-leases) remain separate obligations.

## Compiler ordering

```text
prepare()
@seqcode {
    let begin = read_timestamp()
    let result = run_sample()
    let end = read_timestamp()
    benchmark.consume(result)
    report_time(end - begin)
}
finish()
```

`@seqcode` protects entry, statement order and exit. Surviving work assigned to earlier statements stays before the region. Work inside stays inside and retains statement order. Later work stays after it. Apply this across inlining, link-time optimization and backend scheduling, including independent register work belonging to distinct statements. Callee internals retain their own definition-site policy. Preserve the boundaries on each executed control-flow path.

Constant folding, dead pure work removal, register allocation, within-statement optimization and order-preserving inlining remain legal. Never move a surviving measured operation across a timestamp. The proposed `benchmark.consume` keeps a result observable. Hardware timing may require a target-defined `read_timestamp_serialized()` and explicit completion. Async submission alone measures submission.

A standalone `compiler_fence()` constrains compiler motion of memory accesses in both directions. It is weaker than the full statement contract for pure calculations. A lower schedule may expose a `schedule_fence()` for instruction placement. These compiler constraints, including `@seqcode`, do not require hardware fences, prevent processor speculation, wait for completion or establish inter-thread hb. See [doorbell writes](volatile-and-mmio.md#publishing-a-descriptor).

## Boundaries of this draft

The direct handoffs above do not settle release-sequence propagation through other RMWs, all mixed SC/weak executions, interactions of overlapping SC domains, speculative value cycles or formal axiom wording. Do not infer transformations from those gaps. Useful points of comparison are the C++ draft sections on [order](https://eel.is/c++draft/atomics.order) and [fences](https://eel.is/c++draft/atomics.fences) and the [CUDA C++ memory model](https://docs.nvidia.com/cuda/cuda-programming-guide/05-appendices/cuda-cpp-memory-model.html).
