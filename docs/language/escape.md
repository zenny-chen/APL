# Escape contracts and asynchronous borrows

[Ownership](ownership.md#lifetimes-and-escape) · [Temporary objects](temporary-objects.md) · [Memory domains](memory-domains.md#asynchronous-leases) · [ASC and ASIL](../reference_manual/borrow-lifetimes.md)

> A borrowed reference escapes a function call if any operation may retain access to its referenced storage beyond the completion of that call, including asynchronous operations.

Escape describes **where a borrow can be used**. It is legal when the owner, relevant storage, mapping and permissions remain valid for every such use. Passing a pointer or a descriptor by value still carries its dependencies. Check derived references inside results, aggregates, captures and device descriptors.

## Escape paths

| Path | Example | Required evidence |
| --- | --- | --- |
| No escape | Read a scalar and return it | All access through the argument and derivatives ends by return |
| Return | Return an element view | Each use of the result fits the source loan |
| Storage | Save a pointer in a field, container or global | Bound all retained uses by the backing lifetime |
| Closure | Capture a borrowed slice | Include every invocation and any retention by the callback |
| Thread | Hand work to a worker | Prove transfer, synchronization and the worker's last possible access |
| Asynchronous operation | Queue a GPU, NPU, DSP or DMA command | Hold the lease through verified release of each region |
| Unknown | Indirect or foreign call with insufficient information | Supply a verified contract, arrange safe ownership or reject an unprovable use |

These paths can compose. A closure stored in a queue might launch a device job. Joining the submitting thread alone does not discharge that job's lease. A returned pointer can escape the inner call and still be used safely [in the same full expression](temporary-objects.md#calling-with-an-array-literal).

## Verified summaries

Infer dependencies where possible. Validate declared guarantees against every active path and publish them in ASIL. Separate compilation and indirect calls need equally strong evidence. An absent summary never proves no escape.

| Contract on a callable | Meaning |
| --- | --- |
| `@noescape(p)` | Access derived from p cannot persist after the call. Work internally submitted and fully joined before return may qualify. |
| `@borrows(p)` | The result may borrow from p. Restrict its lifetime accordingly. This alone gives no authority for unrelated storage or asynchronous retention. |
| `@leases(data)` | A submitted operation may retain access to data until its associated release event. The result or a verified enclosing owner must account for that obligation. |

The lease spelling illustrates the proposed interface. Associate the exact operation, resource, interval, access mode and release condition with each lease. A result handle can carry a lease without returning a dereferenceable view. A function can return a view and independently launch work. Record both dependencies. Reject a `@noescape` promise contradicted by either path. For a result that can select either of two inputs, require validity within both lifetimes unless stronger path evidence is available.

## Waiting inside a full expression

Assume the target permits the device to read the temporary's actual storage, the API preserves the mapping, and `wait()` proves **all** relevant accesses have stopped on every path leaving the expression. The examples below sketch APIs, including the error cases.

```text
gpu.dispatch(kernel, [1i32, 2i32].as_ptr()).wait()   # Valid under those assumptions

let pending = gpu.dispatch(kernel, [1i32, 2i32].as_ptr())
pending.wait()                                       # Too late for the temporary

let input = [1i32, 2i32]
let work = gpu.dispatch(kernel, input.as_ptr())
work.wait()                                          # Owner still live
```

Reject the second submission where it creates a loan beyond the initializer. A timeout, a cancellation **request**, submission acknowledgment, host function return or dropping a handle cannot justify early cleanup. Even a method called `wait` may return an error while work continues. On such a path require a proven join, safe retention or another mechanism that preserves all obligations. Reject code with an uncovered path. Lifetime alone cannot make arbitrary host stack storage device-accessible.

## Three ways to submit input

| Strategy | Example sketch | Earliest possible reuse of the original storage |
| --- | --- | --- |
| Borrow | `gpu.dispatch(kernel, input.as_ptr())` | When every conflicting access to that region has ended |
| Transfer ownership | `gpu.dispatch_owned(kernel, move(input))` | The source binding is consumed. The new owner controls eventual release or return. |
| Explicit copy | `gpu.dispatch_copy(kernel, ref input)` | When the copy has finished reading the source and no other conflicting loan remains |

A synchronous snapshot can release the source before returning. An asynchronous DMA copy holds a source lease. A copied descriptor pointing back into the original storage still depends on that storage. An ownership transfer also preserves any nested loans. Never infer a deep copy from a value parameter.

### Staged completion

```text
let task = gpu.dispatch_copy(
    kernel,
    ref input
)

await task.input_released()
prepare_next_input(ref mut input)
await task.completed()
```

Here `input` is writable and the kernel reads a private copy. Successful `input_released()` covers the last read of the source by this operation. The CPU may now prepare another input while the kernel continues. The task retains the private copy and any output obligations. Its completion establishes only the guarantees in that contract. Verify output initialization, execution order, visibility and any required [cache maintenance](memory-domains.md#maintenance-granularity) before host readback.

For a ping-pong buffer, [split](ownership.md#reborrowing-and-splitting) disjoint intervals A and B. While a device reads A, the CPU can update B if its mapping and maintenance requirements also permit it. A shared read lease rules out conflicting writes. An exclusive device write rules out competing reads and writes. With two readers of A, releasing the first never releases the second. Reuse, relocation, unmapping or destruction needs evidence for **all** affected intervals and mappings.

## Structured concurrency

> The lifetime of a borrow shall cover every possible use of the referenced storage, regardless of which processor, thread, or asynchronous execution agent performs the access.

Prefer a bounded task scope for borrowed work. On every exit, including an early return or error, discharge outstanding leases before cleaning up their owners, or transfer those obligations to an established longer-lived owner. A cancellation path must prove quiescence. Merely discarding the only proof of completion cannot license reclamation or conflicting use. Diagnose an unsafe path even if a warning for ignoring a result is disabled.

**Future API work.** The safety rules above guide the design. Task scopes, queues, coroutine suspension, `await` syntax, method names, failure handling and a possible `@must_use` on completion values still need a dedicated asynchronous programming design. The examples make no promise of automatic blocking on handle destruction.
