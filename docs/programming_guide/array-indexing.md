# Index a lookup table

[Programming Guide](README.md) · [Array rules](../language/arrays.md#index-values)

Suppose a decoder uses a byte to select one of 256 operation classes. Use a file-scope immutable array and give all unassigned opcodes class zero.

```text
let opcode_classes = Array<u32, 256>.from_ranges(
    [
        (0x00usz..=0x1Fusz, 1u32),
        (0x20usz..=0x3Fusz, 2u32),
        (0xFFusz..=0xFFusz, 3u32)
    ],
    0u32
)

fn classify(opcode: u8) -> u32 {
    opcode_classes[opcode]
}
```

`classify(0x20u8)` returns 2, `classify(0x40u8)` returns 0 and `classify(0xFFu8)` returns 3. The table length and constructor designators use `usize`. The lookup can use the original `u8` directly. Every possible byte selects a valid slot.

## Handle an unknown position

For a signed input that might fall outside the table, use `get` and handle the absence explicitly. This version preserves the difference between an unassigned opcode and an invalid position.

```text
fn try_classify(i: i32) -> u32? {
    match (opcode_classes.get(i)) {
        some(p) => some(p.load())
        none => none
    }
}
```

| Input | Result | Reason |
| --- | --- | --- |
| `-1i32` | `none` | Negative index |
| `64i32` | `some(0u32)` | Existing slot with the fill value |
| `255i32` | `some(3u32)` | Last slot |
| `256i32` | `none` | First index past the table |

Use `[]` when a missing slot would be an error. AL rejects a known invalid subscript and checks unresolved bounds before access. A valid `get` lookup returns a pointer limited to that element. Use `load()` for a copyable value. For a resource, [borrow or replace the element](array-borrows.md).

## Keep the intended arithmetic width

```text
let i = 255u8
let wrapped = opcode_classes[i + 1u8]               # Slot 0, class 1
let past_end = opcode_classes.get(u16(i) + 1u16)   # Index 256, none
```

The first addition wraps in `u8`. The second widens before adding. If the input is already wide, passing it directly to `get` preserves the ability to detect an invalid position. Writing `opcode_classes.get(u8(257u32))` explicitly selects slot 1 and may trigger a [truncation warning](../compiler/diagnostics.md#integer-truncation-in-array-indices).
