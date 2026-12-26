# Ownership, borrowing and initialization

[Bounded pointers](pointers.md) · [Optional](optional.md) · [Closures](closures.md) · [Device leases](memory-domains.md#asynchronous-leases)

**Design direction.** Ask who releases storage, who may use it and when that use ends. These questions have different answers even when all three refer to one address.

## Owners and views

| Role | Examples | Responsibility |
| --- | --- | --- |
| Owner | `Array<T, N>`, `Buffer<T>`, `Box<T>` | Keep storage live, destroy initialized elements and release owned resources |
| Borrower | `ptr<T>`, `Slice<T>`, `MutSlice<T>` | Use only the authorized range, permissions and lifetime |
| Raw access | `rawptr<T>` | Meet the external access contract at each unsafe use |

Ordinary copyable values can be duplicated. An exclusive resource owner cannot. `move(x)` transfers responsibility and ends use of the old binding until valid reinitialization. `clone()` requests the type's explicit duplication behavior. A cloned buffer has independent storage when its element type permits cloning.

```text
let source = Buffer<i32>(8usz)
let independent = source.clone()
let target = move(source)
let bad = source.length()       # Error. Ownership moved to target.
```

Examples using this constructor assume eight initialized elements. Allocation failure policy and the concrete library API remain open. On normal scope exit the current owner releases its remaining resources exactly once. Interleave destruction and [deferred actions](defer.md#cleanup-order) in reverse registration order. Returning or moving ownership removes that obligation from the old binding. Exception cleanup paths need a separate unwinding design.

`Shared<T>` opts into shared ownership. Each retained owner keeps the resource alive. Sharing ownership alone grants no permission to mutate it concurrently. A future `Weak<T>` can break cycles without keeping T alive. Upgrading it must account for expiration. Reference counting, thread-safe variants and exact APIs remain proposals. AL requires no universal GC or automatic reference count on every borrow. Stronger linear obligations for resources that must be completed explicitly are a future extension.

[Fixed arrays](arrays.md#whole-array-values) inherit copyability from their elements at every extent. A consuming traversal owns the array before visiting its first slot. A [parameter mode](functions.md#parameter-modes) separately states whether a call receives a value or borrows the caller's object.

## Lifetimes and escape

Infer a loan from its source and track its last possible use along each control-flow path. Include derived views, returned references, outstanding calls, closure captures and asynchronous uses. A lexical block bounds local storage even if a pointer value was copied outside it. Reject code that would invalidate a live borrow.

```text
fn invalid() -> ptr<i32> {
    let a = 100i32
    a.as_ptr()                  # Error. Local storage ends on return.
}

var buffer = Buffer<i32>(8usz)
let p = buffer.as_ptr()
buffer.resize(16usz)            # Error. May relocate storage before the load.
let v = p.load()
```

Placing the last use of p before the resize permits the operation when no other loan remains. A view obtained from a temporary cannot be used after that temporary is destroyed. An edit that moves an apparently last use earlier must still account for an escaping closure or a running device.

```text
@borrows(a)
fn first_source(a: ptr<i32>, b: ptr<i32>) -> ptr<i32> {
    a
}

@noescape(p)
fn inspect(p: ptr<i32>) -> isize {
    let (lo, hi) = p.elembnd()
    hi
}
```

A returned loan cannot outlive its source. In the first example, the result lifetime is contained in the lifetime of a. In the second, only an integer can escape. For a conditional choice of a or b, a conservative summary limits the result to the intersection of input lifetimes. The contract `@borrows(a)` narrows the dependency to a and must be checked against the body. `@noescape(p)` forbids retaining access beyond the call through any derivative, return, global, longer-lived container, escaping closure or asynchronous operation. An unjoined job violates the promise. Publish verified summaries through ASIL for separate compilation. Require explicit dependencies when inference is insufficient.

Use [full-expression cleanup](temporary-objects.md#where-cleanup-happens) to find a temporary owner's deadline and [escape summaries](escape.md#verified-summaries) to find every use that must fit. A result dependency and an outstanding asynchronous lease can coexist. Both need evidence.

## Reborrowing and splitting

Shared read pointers can be copied while the source lives. Plain writable pointers carry an exclusive loan that cannot be duplicated. Moving a pointer transfers that loan alone. The buffer remains with its owner.

```text
var data = Buffer<i32>(8usz)
let p = data.as_mut_ptr()
let q = p.offset(2sz)
q.store(20i32)
# A store through p here would conflict with the next use of q.
q.offset(-2sz).store(10i32)
p.store(30i32)                  # OK after the last use of q and its derivatives
```

A derived exclusive pointer temporarily borrows the overlapping access from its parent. In the example the two current addresses differ, but q can reach element zero. A read-only reborrow also suspends conflicting writes. A movable cursor declared with `var` may use `p = p.offset(1sz)` to reposition its one loan when no conflicting child remains.

```text
var data = Buffer<i32>(8usz)
let p = data.as_mut_ptr()
let (left, right) = p.split_at_mut(4usz)
left.offset(3sz).store(30i32)
right.store(40i32)
# right.offset(-1sz) would leave the right view.
```

For this example the cursor starts at the lower end. A checked split at element k partitions [0, N) into [0, k) and [k, N), with each child based at its own start. Both children lose access to the other interval. The parent cannot resume conflicting access until the loans end. The exact API for a cursor starting in the middle remains open.

Independent element regions permit disjoint writes. Sending a view to another worker also requires legal transfer, lifetimes and synchronization. Check [cache maintenance regions](memory-domains.md#maintenance-granularity) separately. Neither copying an address nor annotating two pointers as possibly overlapping permits a data race.

[Atomic borrowing](access-modes.md#atomic-borrows) permits compatible concurrent operations on a shared atomic unit. Changing unit width suspends conflicting access over the affected byte interval. A device lease can keep the child active after the creating scope ends.

## Allocation, access and initialization

[Array constructors](arrays.md#repetition-and-ownership) count destinations separately for each source value. Moving a value can initialize one slot. Reusing it requires a copyable value. A [generator](arrays.md#generation) can produce an independent owner for each slot.

A [fully constructed fixed array](arrays.md#ownership-of-slots) must keep every observable slot initialized. A writable loan permits replacement subject to that invariant. It cannot authorize a destructive move through a derived pointer. Moving the payload out of an optional while leaving `none` preserves the slot.

A capacity of 1024 with three live elements presents three distinct facts.

| Region | Example in element coordinates | Rule |
| --- | --- | --- |
| Allocated storage | [0, 1024) | Capacity limits potential object locations |
| Initialized objects | [0, 3) | Reads and destruction require a live valid value |
| Authorized view | [1, 3) | This particular subview may touch only these two elements |

`buffer.as_ptr()` exposes the initialized prefix [0, 3). The proposed `spare_capacity_mut()` exposes the remaining slots as `MutSlice<Uninit<T>>`. A slot permits initialization without reading a previous T. Establish a valid T before publishing it. A container must track successful initializations, commit only initialized elements and clean up exactly the live ones on partial failure. Out-of-order initialization can require a set of slots rather than one count. The commit and recovery API remains open.

| Operation | Precondition and effect |
| --- | --- |
| `load()` | Read a valid copyable value. An exclusive pointer stored in a slot cannot be duplicated this way. |
| `borrow()`, `borrow_mut()` | Obtain a lifetime-limited shared or exclusive loan without moving the value |
| `clone()` | Invoke explicit duplication on a value that supports it |
| `init(value)` | Establish a new value in an uninitialized slot |
| `store(value)` | Assign under the type's replacement rules, respecting cleanup of the previous live value |
| `replace(value)` | Install the new value and transfer the previous one to the caller |
| `take()` | Move out only when a valid replacement or tracked empty state exists, as with [Optional](optional.md#ownership-of-the-payload) |

A write-only route cannot overwrite a live resource when its cleanup requires reading the previous value. Use initialization or an appropriate replacement operation. A generic read of `ptr<Buffer<i32>>` cannot manufacture a second owner. Each layer of `ptr<ptr<T>>` has its own permissions. Reading a slot never upgrades the inner pointer, duplicates an exclusive loan or grants a mutable borrow from a shared outer loan.

## Observable padding

AL guarantees zero for observable padding in initialized native values. For example, an `f80` layout with a 10-byte encoding in a 16-byte slot has six zero padding bytes. A buffer of eight such values spans 128 bytes. See [logical width and storage](integer-types.md#width-storage-and-alignment). This does not require eagerly clearing unused capacity.

A backend may omit clearing only when no permitted observation can distinguish the result, including a byte view, buffer export or foreign call. For foreign storage, validate or normalize at the boundary before promising the AL representation. Byte equality does not implement floating-point equality. Serialization still needs explicit layout and byte order.
