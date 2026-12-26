# Pass a row and update a grid

[Programming Guide](README.md) · [Array rules](../language/arrays.md#whole-array-values) · [Compiler checks](../reference_manual/array-values.md)

## Choose what crosses the call

A 2 × 3 tile has six elements. Its first row is an array of three. Use a value when the caller needs an independent row, `ref` to inspect it and `ref mut` to edit it in place.

```text
type Row = Array<i32, 3>
type Tile = Array<Row, 2>

fn sum(row: ref Row) -> i32 {
    row[0] + row[1] + row[2]
}

fn clear(row: ref mut Row) -> unit {
    row = Row.repeat(0i32)
}

fn example() -> (i32, i32, bool) {
    var tile: Tile = [[1, 2, 3], [4, 5, 6]]
    let saved = tile[1]
    let before = sum(ref tile[1])
    clear(ref mut tile[1])
    let after = sum(ref tile[1])
    return (before, after, saved == tile[1])
}
```

The result is `(15i32, 0i32, false)`. The saved row still contains 4, 5 and 6. The last call to `sum` reads the updated row. Changing the declaration to `Array<i32, 2, 3>` keeps the same type.

`tile[1, 0]` selects the first element in the second row. `tile[0, 3]` fails at the column check. A flat offset of three would silently read a different row. To inspect just the second row **as a one-row sequence**, use `tile[1usz..<2usz]`. Its first element is a row, not an integer. The [view](../language/arrays.md#borrowing-a-slice) retains the source loan.

## Store a resource

For `Array<Buffer<i32>, 3>`, indexing by value would duplicate a resource owner. Use `get` to borrow, [`replace`](array-borrows.md) to exchange one slot or `move(buffers)` to hand over the complete collection. `foreach move` also consumes the entire array. If the loop exits on its first visit, the traversal cleans the two unvisited buffers. `buffers` remains unavailable.

The same copyability decision applies when the extent is zero. In contrast, an array of sixteen empty integer rows can be copied. Its outer `count()` is 16. Its `scalar_count()` is zero.

## Check a layout assumption

On a target with four-byte `i32` size and alignment, `static_assert(bytewidth(Row) == 12usz)` succeeds. Applying `@align(64)` to a particular tile can place its first row on a 64-byte boundary. The second row still starts twelve bytes later. See [static alignment queries](../language/alignment.md#static-alignment-queries) before choosing a vector access.
