# Check and lower an array index

[Compiler Reference Manual](README.md) · [AL index values](../language/arrays.md#index-values) · [Programmer example](../programming_guide/array-indexing.md)

For `Array<T, N>`, the extent N is a compile-time `usize`. The index expression can have any supported signed or unsigned integer type. Keep the source arithmetic width, the comparison domain and the address calculation width separate.

## From source to an access decision

1. Resolve the index type and check each literal under the selected target profile. Reject `256u8` before considering any enclosing cast. Preserve the source span and value of explicit conversions for [truncation diagnostics](../compiler/diagnostics.md#integer-truncation-in-array-indices).
2. Evaluate the index exactly once under AL arithmetic and conversion rules. Reuse the result for the check and address. Preserve side effects even if the final index is provably valid or the result of a lookup is always `none`.
3. Test `0 <= i < N` on the resulting mathematical value. A comparison can use any representation proven equivalent over the possible inputs. Avoid truncating either operand. In particular, the exclusive bound 256 cannot fit in `u8`.
4. For `[]` and `replace`, diagnose a statically invalid index and retain a checked failure path for unresolved cases. For `get` and `get_mut`, a miss returns `none`. A failed check must not issue an element access or construct a successful borrow.
5. On success, lower the address and apply the [slot access rules](array-borrows.md). A bounds proof alone cannot authorize a write or a copy.

With 256 elements, `255u8 + 1u8` wraps to 0. Widening that addition ahead of the check would reject a valid access. Conversely, narrowing `4294967297u64` to a 32-bit address operand ahead of the check would accept an invalid access. The author can explicitly write `u32(4294967297u64)` to select slot 1.

## Which checks can disappear?

Let [L, H] be a proven inclusive interval for the evaluated index at the access. The lower comparison can disappear if L ≥ 0. The upper comparison can disappear if H < N. For N = 0 or an interval wholly outside [0, N), no success path exists. Preserve the operation's failure behavior.

| Index facts for N = 256 | Possible values | Remaining condition |
| --- | --- | --- |
| `u8` | 0 through 255 | Always valid |
| `i8` | −128 through 127 | `i >= 0` |
| `u16` or `u32` | Unsigned, includes 256 | `i < 256` |
| `i16` | −32768 through 32767 | Both bounds |
| `u32` with an established `@range(0u32..<256u32)` | 0 through 255 | Always valid |

A single unsigned machine comparison can sometimes implement both bounds. Prove equivalence for the chosen widths. Use [range evidence](../language/range-contracts.md) only while it applies to the current value. An intervening write through an alias can invalidate an earlier fact.

## Address arithmetic on the target

Assume a four-byte stride and 256 elements. Index 255 selects bytes 1020 through 1023 relative to the base. The offset requires ten unsigned bits even though the index fits in eight. A backend can zero-extend the validated index, scale in a 32-bit register and add the result to a 64-bit base with full carry. Prove representability of the displacement, the base addition and the whole access footprint in the target address space. Preserve the original allocation and alignment.

An ASIL query can expose the index type, extent, failure policy and relevant contracts. AIR can reuse the evaluated operand and attach the proof to each guarded access. These are logical facts. A backend can eliminate redundant computations without materializing the facts as runtime fields.

## Regression cases

- Use `data.get(next_index())` with a counter. Both a hit and a miss call the function once. A miss reads no element.
- Compare `data[u8(257u32)]` with `data[257u32 % 256u32]`. Both select 1. Only the explicit conversion qualifies for the advisory, at every optimization level.
- Check a 32-bit size target with a wider source index and a 64-bit target with a table crossing a 32-bit address boundary. Verify the final byte address as well as the selected slot.

The [array access model](../../experiments/README.md#array-access) checks example values and guard elimination with unbounded reference arithmetic.
