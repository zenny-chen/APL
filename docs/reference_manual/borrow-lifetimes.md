# Verify temporary owners and asynchronous leases

[Compiler Reference Manual](README.md) · [Temporary objects](../language/temporary-objects.md) · [Escape paths](../language/escape.md#escape-paths) · [Programmer example](../programming_guide/borrow-lifetimes.md)

## Establish cleanup boundaries

Track the owner, storage identity and authorized interval independently of how the address is materialized. Build cleanup scopes for full expressions, blocks and traversals. Register a cleanup when construction completes. A move redirects responsibility to the receiving owner. On each exit edge, walk the scopes left behind and emit the remaining actions in reverse registration order. Preserve pending [deferred actions](../language/defer.md#cleanup-order).

| Source event | Obligation |
| --- | --- |
| Evaluate `f(ref a(), ref b())` | Complete a, then b, each once. Keep both through the enclosing expression. Release b before a. |
| Return an element view | Propagate the backing lifetime through the result, including fields, slices and closures |
| Return an owned array | Preserve the result across local cleanup. Cancel the transferred cleanup at its source. Retain any loans carried inside it. |
| Start `foreach` on a temporary view | Keep the collection and required backing temporaries alive through iterator cleanup |
| Begin `foreach move` | Consume the original array before the first visit, even at length zero |

For a consuming traversal of length N, keep `next` in `[0, N]`. On delivery of slot i, advance `next` to i + 1 and give the binding responsibility for i. A move out of the binding transfers that responsibility again. A local `continue` cleans the current binding if still owned. An outward transfer also releases the suffix `[next, N)`. An early exit on the second visit to a four-element array after transferring slot 0 therefore releases slots 1, 2 and 3. Slot 0 belongs to its recipient. No observable array contains a hole.

## Summarize escapes in ASIL

A proposed semantic projection for `dispatch_copy` follows. The byte interval is half-open and relative to the identified backing allocation. The task events are temporal dependencies, independent of the physical handle ABI.

```json
{
  "call": "dispatch_copy",
  "input": {"name": "input", "mode": "ref", "type": "Array<f32, 256>"},
  "leases": [
    {"storage": "host:A", "bytes": [0, 1024], "mapping": "map7",
     "access": "read", "until": "task.input_released"},
    {"storage": "device:copy", "bytes": [0, 1024], "mapping": "map8",
     "access": "exclusive", "until": "task.completed"}
  ],
  "result_borrows": [],
  "retains_access_after_return": true
}
```

Assume four-byte elements, a fresh device copy and one operation that owns its internal transfer and computation. Its internal writes must finish before kernel reads. An empty set of returned views does not prove `@noescape`. A function such as [`identity`](../language/temporary-objects.md#calling-with-an-array-literal) instead carries a returned dependency and needs no task event.

Record all relevant source identities, path-dependent aliases, mapping lifetimes, access modes and release conditions. Validate summaries against bodies or trusted external contracts. If a body starts retaining inputs beyond return, invalidate callers that relied on no escape even when types and calling conventions are unchanged. Resolve indirect calls conservatively across the possible targets.

## Check every exit

At a conflicting use or cleanup, find every outstanding overlapping lease on the same backing storage, including aliases through different mappings. Require evidence that **each** incompatible use has ended before this action. Check mapping, synchronization and [maintenance domains](../language/memory-domains.md#maintenance-granularity) separately. At a control-flow merge, a loan still outstanding on any incoming path needs an obligation on that path.

- **AIR-H** retains owners, transfers, result dependencies and per-region lease endpoints.
- **AIR-M** assigns copies, queue dependencies, cleanup edges and final-use events. A private copy may split source release from task completion. A zero-copy alternative must honor any promised early release.
- **AIR-L** lowers waits, mapping retention, visibility operations and reclamation. Verify error and cancellation edges as well as successful completion. Do not equate an enqueue acknowledgment with device quiescence.

## Regression cases

| Case | Expected decision |
| --- | --- |
| Borrow a temporary, return the view, load in the enclosing initializer | Accept if the result dependency is verified |
| Store that view in an anonymous struct and read it next statement | Reject the escaping field |
| Borrow a temporary for a device and synchronously join in the same expression | Accept only with device-accessible storage and verified cessation on all exits |
| Join in the next statement or allow timeout with work outstanding | Reject an uncovered temporary cleanup |
| Two tasks read A, one releases A | Permit compatible reads. Reject overwrite or reclamation until both release A. |
| Host refills disjoint B during a read of A | Require independent access and safe mapping and maintenance operations |
| Drop the only completion handle | Require another retention or join proof before conflicting use or cleanup |
| Device releases A after writing it | Check initialization and visibility before a host read |

The [trace experiment](../../experiments/README.md#array-values-and-lifetimes) covers a subset of these decisions. A production checker must also reason about control-flow paths and target-specific mappings.
