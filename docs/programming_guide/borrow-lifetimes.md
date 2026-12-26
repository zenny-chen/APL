# Keep an input alive through its last use

[Programming Guide](README.md) · [Full expressions](../language/temporary-objects.md) · [Escape contracts](../language/escape.md) · [Compiler checks](../reference_manual/borrow-lifetimes.md)

## Use a short-lived input

```text
@borrows(p)
fn identity(p: ptr<i32>) -> ptr<i32> { p }

let value = identity([2i32, 4i32, 6i32].as_ptr()).offset(1sz).load()
```

The load reads 4. The array lives through the final load, even though `identity` has returned. Saving just the returned pointer to load later would leave it pointing into an expired array. Name the owner to keep it alive across statements.

```text
let source = [2i32, 4i32, 6i32]
let p = identity(source.as_ptr())
let value = p.offset(1sz).load()
```

A `foreach` source has its own cleanup scope. You can traverse a temporary without naming it. A pointer copied out of the loop still needs an owner that outlives the traversal.

## Refill while a kernel runs

Suppose a CPU prepares input A while the GPU works on B. In the following **API sketch**, a successful copy reads A into private device storage. The task reports when it has finished reading A and separately reports completion of the computation. Assume a compatible mapping, synchronized memory and no other users of A.

```text
let task = gpu.dispatch_copy(kernel, ref input_a)
await task.input_released()
prepare_next_input(ref mut input_a)
await task.completed()
```

| Moment | May the CPU overwrite A? | May it consume the result? |
| --- | --- | --- |
| Submission acknowledged | No | No |
| Copy releases A | Yes | No |
| Kernel completes successfully | Yes | After required visibility and initialization checks |

If another device still reads A, wait for that reader too. If the kernel works directly on A, the copy-release point in this example does not exist. Use the actual last-use guarantee. For two views into one allocation, check disjoint [maintenance regions](../language/memory-domains.md#maintenance-granularity) before flushing one while the other is live.

## Leave the scope safely

For borrowed work, cover early returns and failures as well as success. A timeout can leave a job running. Keep the owner and mapping live until the contract guarantees release. If work must outlive the caller, transfer ownership or arrange an independent copy. A pointer copied into another command buffer still refers to the same data. The spelling of task scopes and `await` remains [future work](../language/escape.md#structured-concurrency).
