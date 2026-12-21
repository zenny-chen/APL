# Floating-point types and conversions

[Design index](../../README.md#language-design-notes) · [Arithmetic contracts](arithmetic-contracts.md) · [Integer conversions and bitcast](conversions.md)

**Design direction.** A type identifies a numerical format. A contract describes the operations on it. A target profile reports which operations can run natively. These are three separate decisions. For instance, a device might load `bf16`, multiply a pair of matrices with `f32` accumulation and lack scalar `bf16` division.

## Binary formats

The following table defines the format names used in the draft. The profile column is a **proposal** for availability. Core names belong in the front end even on targets that need software lowering. A target that cannot meet a required contract must diagnose it. Support for storage alone does not establish support for arithmetic.

| AL name | Format | Bits | Exponent bits | Fraction bits | Precision | Bias | Profile |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| `f16` | binary16 | 16 | 5 | 10 | 11 | 15 | Core |
| `bf16` | bfloat16 | 16 | 8 | 7 | 8 | 127 | Core |
| `f32` | binary32 | 32 | 8 | 23 | 24 | 127 | Core |
| `f64` | binary64 | 64 | 11 | 52 | 53 | 1023 | Core |
| `f80` | x87 extended | 80 | 15 | 63 | 64 | 16383 | Optional |
| `f128` | binary128 | 128 | 15 | 112 | 113 | 16383 | Optional |

Each row includes a sign bit. Precision counts the leading significand bit of a normal value. Only `f80` stores that bit explicitly in this table. It also has unsupported operand encodings. The [scalar bitcast rule](conversions.md#scalar-bitcast) therefore does not automatically admit every 80-bit integer as an `f80`. Its object size may include padding. See [width, storage and alignment](integer-types.md#width-storage-and-alignment).

| Type | Largest finite magnitude, approximate where marked | Smallest positive normal | Smallest positive subnormal | Gap above 1 |
| --- | ---: | ---: | ---: | ---: |
| `f16` | 65504 | `2^-14` | `2^-24` | `2^-10` |
| `bf16` | ≈ 3.390 × 10³⁸ | `2^-126` | `2^-133` | `2^-7` |
| `f32` | ≈ 3.403 × 10³⁸ | `2^-126` | `2^-149` | `2^-23` |
| `f64` | ≈ 1.798 × 10³⁰⁸ | `2^-1022` | `2^-1074` | `2^-52` |
| `f80` | ≈ 1.190 × 10⁴⁹³² | `2^-16382` | `2^-16445` | `2^-63` |
| `f128` | ≈ 1.190 × 10⁴⁹³² | `2^-16382` | `2^-16494` | `2^-112` |

## Literals and inference

An unconstrained floating literal defaults to **`f32` on every target**. This includes `1.0` and `1e3`. A suffix fixes a type. A directly annotated initializer can supply the type of an unsuffixed literal. Parse the source digits with sufficient precision and round **once** to the resolved format using nearest, ties to even. Never parse through a host `double` or an intermediate `f32` if it changes the result.

```text
let default_value = 0.1          # f32
let direct: f64 = 0.1            # Same bits as 0.1f64
let extended = f64(0.1f32)       # Widen an already rounded value
let half = 1.5f16
let brain = 1.5bf16
```

| Expression | Result type | Expected bits |
| --- | --- | --- |
| `0.1` without context | `f32` | `0x3DCCCCCD` |
| `direct` | `f64` | `0x3FB999999999999A` |
| `extended` | `f64` | `0x3FB99999A0000000` |

A direct named call resolves the argument type before [exact overload lookup](overloading.md#direct-calls-and-literals). With only `process(f64)`, `process(0.1)` fails. Use `process(0.1f64)`. An annotation cannot override a suffix or widen a typed variable implicitly. A concrete diagnostic policy for literal overflow remains open.

## Conversion rules

Ordinary scalar arithmetic requires matching types. Select the destination explicitly before the operation. Floating conversions have their own rules, independent of [integer wrapping](conversions.md#integer-conversion-policies).

| Direction | Default | Example |
| --- | --- | --- |
| Integer to float | Nearest, ties to even | `f32(16777217i32)` gives 16777216 |
| Float to float | Nearest, ties to even when rounding is needed | `f16(2049.0f32)` gives 2048 |
| Float to integer | Toward zero, then check representability | `i32(-2.75f32)` gives −2 |
| Equal-width bit reinterpretation | Preserve logical bits under the bitcast rules | `bitcast<u32>(1.0f32)` gives `0x3F800000u32` |

Explicit modes use `cast.rne<T>`, `cast.rtz<T>`, `cast.rup<T>`, `cast.rdn<T>` and `cast.rna<T>`. For −2.75 to `i32` the results are −3, −2, −2, −3 and −3 respectively. An explicit mode overrides the ambient default for that operation. [Input subnormal handling](arithmetic-contracts.md#subnormals-and-signed-zero) applies before rounding. Check the rounded integer against the destination range. For example, RTZ on 127.75 fits `i8`, while RNE produces 128 and requires an out-of-range policy.

**Proposed exceptional conversions.** For a saturating float-to-integer conversion, clamp finite out-of-range results and infinities to the appropriate bound. Map NaN to zero and report invalid. For a checked conversion, distinguish invalid NaN from an out-of-range result. The default response of plain `T(x)` in these cases, the status flags, the checked result type and any wrapping mode for nonfinite inputs still require review. Do not silently adopt a host cast or assume the integer-to-integer modulo rule.

### Widening and narrowing

A floating `widen<T>()` requires exact representability of **every finite source value** and preservation of required special categories, including signed zeros. Check the format pair even when the operand happens to be 1.0. NaN payload handling follows the arithmetic contract. Use `narrow<T>()` for the reverse direction of a strict containment relation. Use an explicit numerical cast when neither format contains the other.

```text
fn combine(x: f16, y: bf16) -> f32 {
    x.widen<f32>() + y.widen<f32>()
}
```

Both `f16` and `bf16` widen to `f32`. The value 1025 is exact in `f16` and inexact in `bf16`. The value `2^30` is finite in `bf16` and exceeds the `f16` range. Thus `x + y` in the example would be an error, as would `x.widen<bf16>()`. Use `cast.rne<bf16>(x)` to request a rounded conversion. The destination format must be explicit when a bit count cannot identify it.

## Extension catalogue

**Proposals.** The following names document candidates for target profiles. They do not promise first-release support. Follow the [ONNX FP8 format definitions](https://onnx.ai/onnx/technical/float8.html) for the four encodings below.

| Type | Exponent / fraction | Bias | Max finite | Infinity | Negative zero |
| --- | --- | ---: | ---: | --- | --- |
| `f8e4m3fn` | 4 / 3 | 7 | 448 | No | Yes |
| `f8e4m3fnuz` | 4 / 3 | 8 | 240 | No | No |
| `f8e5m2` | 5 / 2 | 15 | 57344 | Yes | Yes |
| `f8e5m2fnuz` | 5 / 2 | 16 | 57344 | No | No |

The bit pattern `0x38` means 1.0 in E4M3FN and 0.5 in E4M3FNUZ. The pattern `0x80` changes from negative zero to NaN. Neither `f8` alone nor just the exponent and fraction counts determine a format.

| Family | Candidate representation | Design boundary |
| --- | --- | --- |
| Decimal | `d32`, `d64`, `d128` | Decimal32, decimal64 and decimal128 offer 7, 16 and 34 significant decimal digits. Decide encoding and ABI separately. |
| Small binary | `f6e3m2`, `f6e2m3`, `f4e2m1` | Distinguish standalone objects from packed tensor elements. |
| Shared scale | `BlockScaled<f4e2m1, f8e8m0, 32>` | One E8M0 scale per 32 elements in the OCP MXFP4 example. MXFP6 and MXFP8 use their respective element formats. |
| Graphics | R11G11B10 and RGB9E5 | Model channel packing and shared exponents as storage layouts. |
| Tensor computation | `tf32` | A candidate compute mode for `f32` inputs, with explicit precision permission. |
| Custom formats | ASIL and AIR descriptors | Include radix, bias, leading bit, special values, subnormals and reserved encodings before exposing generic AL syntax. |

For 32 packed FP4 elements the payload occupies 16 bytes. Adding one shared 8-bit scale gives 17 bytes before alignment or framing. See the [OCP Microscaling Formats specification](https://www.opencompute.org/documents/ocp-microscaling-formats-mx-v1-0-spec-final-pdf).

## Atomic operations

[Atomic `f32` and `f64`](atomic-operations.md#floating-point-atomics) require per-operation support. CAS compares representation bits. Arithmetic RMWs must meet the effective contract. With strict binary32 addition, the three contributions 16777216, 1 and −16777216 can sum to either zero or one in different serializations. Even `seq_cst` does not choose a repeatable arrival order.

## Format and target queries

**Proposed interfaces.** Query the format separately from the implementation.

- Layout and precision use `bitwidth(T)`, `bytewidth(T)`, `alignof(T)`, `exponent_bits(T)`, `fraction_bits(T)`, `precision_bits(T)` and `exponent_bias(T)`.
- Bounds use `float.max(T)`, `float.lowest(T)`, `float.min_normal(T)`, `float.min_subnormal(T)` and `float.epsilon(T)`.
- Format capabilities use `float.has_infinity(T)`, `float.has_nan(T)`, `float.has_signed_zero(T)` and `float.has_subnormal(T)`. Diagnose requests to construct unsupported values.
- `target.supports_float(f80)` should accept a recognized format descriptor without first requiring usable `f80` objects. Guard operations with [static selection](compile-time-evaluation.md#static-conditional-compilation).
- `target.supports_native_mul(T)`, `target.supports_native_fma(T)` and `target.supports_native_subnormal(T)` are candidate backend queries. A complete answer may depend on the operation, input and output directions, rounding and exception policy. Record these dependencies for incremental builds.
