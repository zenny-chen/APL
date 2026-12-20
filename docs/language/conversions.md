# Integer conversions and bit reinterpretation

[APL overview](../../README.md#language-design-notes) · [Integer types](integer-types.md) · [Operators](operators.md) · [Bit operations](bit-operations.md)

**Design direction.** AL makes the point of conversion visible. Convert before addition to change the arithmetic width. Convert afterwards to change the type of the result already computed.

```text
let a = 200u8
let b = 100u8
let small = a + b                             # 44u8
let late = u32(a + b)                         # 44u32
let early = u32(a) + u32(b)                   # 300u32
let wide = a.widen<u32>() + b.widen<u32>()   # 300u32
```

There is no implicit integer promotion. A wider destination annotation cannot recover the carry lost by an earlier addition. Each conversion evaluates its operand once. These rules concern integer sources and destinations. See [floating-point conversions](floating-point.md#conversion-rules) for rounding and exceptional inputs. Boolean values and characters have separate rules.

## Integer conversion policies

Let *x* be the mathematical value of the input, *T* the destination type, *N* = `bitwidth(T)`, and *L* and *H* the inclusive bounds of *T*.

| Form | Rule |
| --- | --- |
| `T(x)`, `cast.wrap<T>(x)` | Reduce *x* modulo `2^N`, then interpret the resulting *N* bits as *T*. |
| `cast.saturate<T>(x)` | Return `min(max(x, L), H)` in *T*. |
| `cast.checked<T>(x)` | Report success with the exact value in *T* if *L* ≤ *x* ≤ *H*. Otherwise report overflow. |

For wrapping, take the unique nonnegative residue *r* below `2^N`, including for negative inputs. For a signed destination with *r* ≥ `2^(N-1)`, return *r* − `2^N`. Otherwise return *r*. This rule applies equally to narrowing, widening and changing signedness at the same width.

Checked conversion shares the open result interface of [checked addition](operators.md#integer-addition). A reported overflow can be a valid constant result. Failure to evaluate a required constant is a separate diagnostic.

### Reference values

All inputs have type `i32`. The last column checks the **original** value against the unsigned eight-bit range.

| Input | Wrap to i8 | Saturate to i8 | Wrap to u8 | Saturate to u8 | Checked u8 |
| ---: | ---: | ---: | ---: | ---: | --- |
| -300 | -44 | -128 | 212 | 0 | Overflow |
| -129 | 127 | -128 | 127 | 0 | Overflow |
| -128 | -128 | -128 | 128 | 0 | Overflow |
| -1 | -1 | -1 | 255 | 0 | Overflow |
| 0 | 0 | 0 | 0 | 0 | 0 |
| 127 | 127 | 127 | 127 | 127 | 127 |
| 128 | -128 | 127 | 128 | 128 | 128 |
| 200 | -56 | 127 | 200 | 200 | 200 |
| 255 | -1 | 127 | 255 | 255 | 255 |
| 256 | 0 | 127 | 0 | 255 | Overflow |
| 300 | 44 | 127 | 44 | 255 | Overflow |

### Saturate directly to the destination

```text
let x = -1i32
let direct = cast.saturate<u8>(x)       # 0u8
let staged = u8(x.narrow_saturate(8))   # -1i8, then 255u8

let y = 200i32
let signed = y.narrow_saturate(8)        # 127i8
let unsigned = y.narrow_saturate<u8>()   # 200u8
```

The intermediate `i8` in the staged expression changes the result. A backend must compare against the final range before losing any relevant high bits or changing the interpretation of a negative source.

## Direction and signedness

A width argument selects a fixed-width result with the source signedness. A type argument selects the exact destination, including its signedness and any [size type identity](integer-types.md#size-types-and-identity). Require positive compile-time widths and supported integer types. Resolve aliases before testing widths.

| Width form | Explicit type form | Width requirement | Policy |
| --- | --- | --- | --- |
| `x.widen(N)` | `x.widen<T>()` | Larger | Wrap |
| `x.narrow(N)` | `x.narrow<T>()` | Smaller | Wrap |
| `x.narrow_wrap(N)` | `x.narrow_wrap<T>()` | Smaller | Wrap |
| `x.narrow_saturate(N)` | `x.narrow_saturate<T>()` | Smaller | Saturate |
| `x.narrow_checked(N)` | `x.narrow_checked<T>()` | Smaller | Checked |

The directional forms add a static check to the corresponding conversion. A wider bit pattern can still change a negative value when the destination is unsigned. Use `cast.checked<T>` if the mathematical value must survive a signedness change.

```text
let x = -1i8
let a = x.widen(16)           # -1i16
let b = x.widen<u16>()        # 65535u16
let c = cast.checked<u16>(x)  # Overflow
let d = u8(x)                 # 255u8, same width
let e = d.widen<i16>()        # 255i16
```

In a wrapping widening conversion, sign-extend a signed source and zero-extend an unsigned source. Interpret that pattern in the requested destination. The following explicit operations choose the fill independently of the source type.

| Operation | High bits | Result type |
| --- | --- | --- |
| `x.sign_extend(N)` | Replicate the original most significant value bit | `Int<N>` |
| `x.zero_extend(N)` | Fill with zero | `UInt<N>` |

Both require a strictly larger width. For `x = 0xFFu8`, `x.sign_extend(16)` produces `-1i16` while `x.widen<i16>()` produces `255i16`. For `x = -1i8`, `x.zero_extend(16)` produces `255u16`.

### Diagnostic cases

Assume `x: i32` and a runtime value `n: u32`. Each row is independent.

| Expression | Expected diagnostic |
| --- | --- |
| `x.widen<i16>()` | Expected more than 32 value bits, got 16 |
| `x.narrow<i64>()` | Expected fewer than 32 value bits, got 64 |
| `x.widen<u32>()` | Equal widths. Use `u32(x)` for wrapping signedness conversion |
| `x.narrow(n)` | The result type requires a compile-time width |
| `x.narrow(0)` | Width must be positive |
| `x.narrow<UInt<24>>()` on a target without `UInt<24>` | Unsupported destination type |
| `bitcast<u16>(x)` | Logical widths differ |

## Scalar bitcast

`bitcast<T>(x)` reinterprets a logical bit pattern without arithmetic, rounding or saturation. The source and destination must have equal logical widths and specified bit representations. A valid cast preserves every logical bit. It neither observes nor supplies object padding. Equal storage sizes alone are insufficient.

A bitcast cannot create [pointer provenance](pointers.md#provenance-and-comparisons), ownership rights or a valid optional from arbitrary storage. Use a checked element cast or [address-space conversion](memory-domains.md#address-space-conversion) for a pointer view.

**Initial scope.** Admit scalar pairs for which every possible input pattern is valid in the destination. Exclude pointers, aggregates and types with unspecified or restricted representations until their rules are defined. A padded `UInt<24>` occupying four bytes cannot be bitcast to `u32`.

For an IEEE 754 binary32 `f32`, the following operations preserve the sign of zero and the payload of a NaN across a round trip with no intervening floating-point arithmetic.

```text
define ONE_BITS = bitcast<u32>(1.0f32)                 # 0x3F800000u32
define NEG_ONE = bitcast<f32>(ONE_BITS | 0x80000000u32)
define ZERO_BITS = bitcast<u32>(bitcast<f32>(0x80000000u32))
define NAN_BITS = bitcast<u32>(bitcast<f32>(0x7FC01234u32))

fn exponent_bits(x: f32) -> u32 {
    (bitcast<u32>(x) /> 23u32) & 0xFFu32
}
```

`NEG_ONE` is −1.0. `ZERO_BITS` is `0x80000000u32` and `NAN_BITS` is `0x7FC01234u32`. The exponent example extracts the stored field without removing the bias. Scalar reinterpretation itself requires no memory access or byte-order conversion.

## Compiler obligations

1. **ASC** checks direction, target support and type identity before lowering. Use the same logical widths and policies at [compile time](compile-time-evaluation.md) and runtime.
2. **ASIL** exposes the source and result types, conversion kind and overflow policy. A tool can distinguish explicit promotion before arithmetic from conversion of its result.
3. **AIR** preserves source and destination widths, signedness and policy. After the static direction check, `x.narrow_saturate<u8>()` and `cast.saturate<u8>(x)` for `x: i32` can share one operation. Keep bit reinterpretation distinct from numeric casts.
4. **Backends** can fuse a shift and saturating narrow only when the count, fill, rounding and saturation semantics agree. For example, an arithmetic right shift of 384 by 8 followed by saturation to `i8` yields 1. Rounding to nearest before saturation would yield 2.

## Extensions for review

- **Widening arithmetic.** Consider `add.widen<i16>(a, b)`, `mul.widen<i32>(a, b)` and `mad.widen<i32>(a, b, acc)` for narrow inputs. Specify intermediate widths and accumulator overflow before adopting these operations.
- **Vector bitcast.** One possible convention assigns lane zero the least significant bits. Under this proposal, four eight-bit lanes in order `[0x11, 0x22, 0x33, 0x44]` yield `0x44332211u32` on either byte order. Memory loads and stores still follow their own byte-order rules. Lane layout and eligible vector types remain open.
