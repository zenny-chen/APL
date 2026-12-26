# Integer types and target capabilities

[APL overview](../../README.md#language-design-notes) · [Type system](type-system.md) · [Conversions](conversions.md) · [Operators](operators.md)

**Design direction.** Choose a fixed width for a value with a specified range, a size type for target-dependent indexing, or an explicit width parameter for a specialized algorithm. The chosen type determines arithmetic, even if the machine uses a wider register.

## The ten named types

The proposed portable profile has eight fixed-width types and two target-sized types. Signed integers use two's complement. The sign bit counts toward the logical width.

| Width in bits | Signed | Unsigned | Example literals |
| --- | --- | --- | --- |
| 8 | `i8` | `u8` | `7i8`, `7u8` |
| 16 | `i16` | `u16` | `7i16`, `7u16` |
| 32 | `i32` | `u32` | `7i32`, `7u32` |
| 64 | `i64` | `u64` | `7i64`, `7u64` |
| Target size width | `isize` | `usize` | `7sz`, `7usz` |

For a width of *N* bits, unsigned values range from 0 through `2^N` − 1. Signed values range from −`2^(N-1)` through `2^(N-1)` − 1. Every bit pattern of that width denotes an integer. The [text types](text.md#types-and-invariants) and `bool` remain separate types.

### Size types and identity

The compilation target defines a common width for `isize` and `usize`. Use `usize` for sizes and fixed-array extents and `isize` for signed offsets. [Array subscripts](arrays.md#index-values) accept all supported integer types directly. A size type retains its own identity in assignments, signatures, [overload lookup](overloading.md#direct-calls-and-literals) and ASIL, even when its layout matches a fixed-width integer. A [transparent alias](type-system.md#transparent-type-aliases) preserves that identity.

```text
type Index = usize
let i: Index = 4usz
let delta: isize = -1sz
let count = i + 1usz                # usize
let invalid = i + 1u64              # Error even on a 64-bit target
let serialized = cast.checked<u32>(count)
```

Given overloads `visit(usize)` and `visit(u64)`, `visit(4usz)` and `visit(4u64)` select different declarations on every target. A target ABI can pass both values in the same kind of register. A portable binary format should specify an explicit field width and byte order.

### Literal checks

A suffix fixes the type before lookup. Check the literal against that type's range on the selected target. A directly annotated initializer may supply an unsuffixed literal's type. A typed value needs an [explicit conversion](conversions.md#integer-conversion-policies) to change type.

| Source | Expected outcome |
| --- | --- |
| `let x: u8 = 255` | Fits the annotation |
| `let x: u8 = 256` | Range error |
| `let x = 256u8` | Range error at the literal |
| `for i in 0u8..=255u8 { visit(i) }` | Valid [full-width iteration](control-flow.md#full-width-iteration). The index has type `u8` even though the count is 256. |
| `let x: u8 = 1u16` | Type mismatch even though 1 fits |
| `let x = u8(256u16)` | Wraps to `0u8` |
| `let x = 4294967296usz` | Range error at size width 32, valid at 64 |

Range checking a literal and evaluating a conversion are separate steps. In `u16(256u8)` the invalid operand fails before the outer conversion can run. For [direct calls](overloading.md#direct-calls-and-literals), `i32` remains the proposed unsuffixed integer default. Floating literals default to `f32`.

## Parameterized widths

`Int<N>` and `UInt<N>` request a signed or unsigned integer with exactly *N* value bits. The width must be a positive compile-time integer supported by the selected target. A backend can implement a supported width with several instructions. Silently rounding the arithmetic width up to the nearest register size would change the program.

**Proposal for type identity.** Canonicalize `UInt<32>` to `u32` and `Int<16>` to `i16`, and likewise for the other fixed widths. The two spellings then cannot introduce distinct overloads. Width alone never selects `usize` or `isize`.

A 24-bit example on a target with unsigned 24-bit support gives three independent checks.

```text
type Word = UInt<24>
let all_bits = Word(0xFFFFFFu32)
let next = all_bits + Word(1u32)              # 0
let full = bit.reduce_and(all_bits)           # true
let same = all_bits </ 24u32                  # 0xFFFFFF
```

The [shift count](operators.md#shift-counts) wraps modulo 24. A mask of 23 gives the wrong answer. The [bit reduction](bit-operations.md#width-and-signedness) observes exactly 24 bits.

## Width, storage and alignment

All three queries use the selected target during [compile-time evaluation](compile-time-evaluation.md).

| Query | Meaning | Example for a padded `UInt<24>` |
| --- | --- | ---: |
| `bitwidth(T)` | Logical width in bits, including any sign bit | 24 |
| `bytewidth(T)` | Object size in eight-bit bytes, including padding, like `sizeof` | 4 |
| `alignof(T)` | Required object alignment in bytes | 4 |

An [object alignment query](alignment.md#static-alignment-queries) can reflect stronger placement than `alignof(T)`. For a standalone integer object, `bytewidth(T) >= ceil(bitwidth(T) / 8)`. The target layout supplies the actual size and alignment independently. The 4-byte layout above is illustrative. A packed stream of 24-bit samples can still use three bytes per sample.

A familiar ABI example is the 80-bit x87 extended format. A 12-byte object on i386 and a 16-byte object on AMD64 can carry the same 80-bit encoding. These examples describe System V layouts and make no commitment to an AL extended floating-point type.

[Observable padding](ownership.md#observable-padding) is zero for initialized native values. [Element offsets](pointers.md#position-and-bounds) use the storage stride. Safety calculations must not wrap.

## Target queries

`target.supports_uint(N)` and its signed counterpart `target.supports_int(N)` ask whether a width is available to AL. For a valid positive width, the query returns a compile-time `bool` even when the answer is false. It does not instantiate the type. Query a native operation only after establishing that its operand types exist.

```text
define HAS_U24 = target.supports_uint(24)

@if_enabled(HAS_U24) {
    define NATIVE_MUL = target.supports_native_mul(UInt<24>)
    @if_enabled(NATIVE_MUL) {
        run_native_u24_schedule()
    } else {
        run_portable_u24_schedule()
    }
} else {
    run_masked_u32_schedule()
}
```

The three schedule names stand for implementations of the same algorithm. The last must preserve every observable 24-bit result. [Static selection](compile-time-evaluation.md#selection-rules) keeps the unavailable type out of semantic analysis. An ordinary runtime `if` checks both arms.

A native operation query such as `target.supports_native_mul(T)` or `target.supports_native_saturating_cast(i32, i8)` asks about a specific operation on the selected device. A false answer allows a legal software lowering. A true answer alone gives no latency or throughput guarantee. ASC should track target-dependent definitions per compilation configuration and reevaluate them when the target changes.

## Decisions still open

- Decide whether every profile must support 128-bit integers and whether to add short names and literal suffixes for them.
- Specify the limits on parameterized widths and the exact result types of layout queries.
- Specify representable span limits across address spaces for checked [pointer differences](pointers.md#provenance-and-comparisons).
- Specify how backends classify native operations, including the result width and overflow policy of multiplication.
