# Borrow or replace an element

[Programming Guide](README.md) · [Access API](../language/arrays.md#element-access) · [Ownership](../language/ownership.md)

## Update one slot

Use `get_mut` when a caller might supply an invalid position. This example uses a writable fixed array in a function body. The match consumes the temporary optional and the exclusive borrow ends after the store.

```text
var samples = [10i32, 20i32, 30i32]
let index = 1i32
let updated = match (samples.get_mut(index)) {
    some(p) => {
        p.store(42i32)
        true
    }
    none => false
}
```

The result is `true` and the array contains `[10, 42, 30]`. Starting instead with `index = -1i32` yields `false` and leaves all three elements alone. For either endpoint, use `first()` or `last()` to read and `first_mut()` or `last_mut()` to write. All four return `none` on an empty array.

## Choose how far a pointer may move

```text
let data = [10i32, 20i32, 30i32]
let slot = data.get(1u8).value()
let cursor = data.as_ptr().offset(1sz)

let current = slot.load()              # 20
let previous = cursor.offset(-1sz).load()  # 10
let next = cursor.offset(1sz).load()       # 30
```

The constant index 1 is present, so `value()` is valid here. Both pointers start at 20. Pass `slot` to a function that should see only that element. Moving it forward once reaches its end cursor. Loading there is invalid. The whole-array cursor can reach both neighbors. For a writable whole-array borrow, use `as_mut_ptr()` subject to the usual loan checks.

## Transfer a resource

A buffer owns its allocation. Reading `buffers[i]` by value would require a copy, and `move(buffers[i])` would leave the array incomplete. To inspect the buffer, pass the pointer from `get(i)` to a borrowing function. To keep the old buffer, install its replacement in the same operation.

```text
var buffers = Array<Buffer<u8>, 2>.generate(
    fn(i: usize) -> Buffer<u8> { Buffer<u8>(64usz) }
)
let incoming = Buffer<u8>(128usz)
let old = buffers.replace(1u8, move(incoming))
```

Slot 1 now owns the 128-element buffer. `old` owns the original 64-element buffer. The array still has two initialized slots. End conflicting borrows before replacement.

If a slot can genuinely be vacant, choose `Array<Optional<Buffer<u8>>, 2>`. Taking the payload of a mutable optional installs `none` in that slot. Both optionals remain initialized even when neither holds a buffer.
