# Compile-time evaluation

[APL overview](../../README.md) · [Definitions](definitions.md) · [Operators](operators.md) · [Type system](type-system.md)

**Design direction.** A [definition](definitions.md) requires a value at its declaration. On a function, `@comptime` marks a candidate for compile-time evaluation. On an `if`, it requires [static branch selection](#static-conditional-compilation). A compiler optimization can also precompute ordinary expressions when doing so preserves observable behavior.

## Static conditional compilation

**Design direction.** `@comptime if` selects whole blocks while compiling a particular configuration. Selection is mandatory even with optimizations disabled. The selected block can still perform runtime work.

```text
define USE_DEVICE_QUEUE: bool = false

@comptime if (USE_DEVICE_QUEUE) {
    submit_device(packet)
} else {
    submit_host(packet)
}
```

A host build needs `submit_host` and the runtime value `packet`. It can compile without a declaration of `submit_device`. Changing the definition to `true` makes that declaration necessary. An ordinary `if` checks both bodies even when the optimizer can prove its condition false.

### Selection rules

1. **Scan and parse the entire construct.** Every branch must be valid AL syntax, including nested branches. Report malformed expressions, unmatched delimiters and unterminated comments anywhere. A conditional cannot splice tokens, half a declaration or part of a parameter list into its surroundings.
2. **Select in source order.** The leading attribute covers the entire `if` / `else if` / `else` chain. Each reached test must evaluate at compile time to a [scalar `bool`](type-system.md#boolean-type). Stop at the first true test. Skip semantic checks on later tests. A runtime input, a non-Boolean result or a failed required evaluation is an error. ASC cannot fall back to a runtime branch.
3. **Analyze the selected block.** Resolve names, check types and enforce required evaluations there. Inactive bodies contribute no bindings, required evaluations, symbol dependencies or executable AIR to this configuration. Apply the same rules recursively inside the selected block.
4. **Preserve runtime behavior.** Lower only the chosen block, with no runtime test for the static choice. When all tests are false and there is no `else`, a statement contributes no code.

The editor can retain the complete syntax tree and dim inactive regions. If a configuration input changes, ASC must revisit selection and refresh the active dependencies. Compiling a single configuration gives no guarantee that inactive bodies are semantically valid elsewhere.

### Selecting a block expression

**Proposed syntax.** Use the [block result rule](expressions.md#block-expressions) to bind a value outside the conditional. Require a final `else` in value position so every configuration has a result.

```text
define HAS_TENSOR: bool = false
define HAS_SIMD: bool = true

let result = @comptime if (HAS_TENSOR) {
    tensor_matmul(a, b)
} else if (HAS_SIMD) {
    simd_matmul(a, b)
} else {
    scalar_matmul(a, b)
}
```

Here ASC checks the call to `simd_matmul` and infers the type of `result` from its return type. The other two calls need no declarations in this build. The matrices may arrive at runtime. Using `define` instead of `let` would also require the selected result itself to be computable at compile time.

The [function selection example](functions.md#selecting-a-function-at-compile-time) chooses a callable while keeping its arguments dynamic. A [unit-valued conditional](unit-and-never.md#functions-and-blocks) can retain an observable operation in only one configuration.

### Front-end test cases

Assume `ready()` reads a device register and returns `bool`. Assume `missing()` has no declaration. Each row stands alone.

| Input | Expected result |
| --- | --- |
| `@comptime if (false) { missing() }` | Accept. There is no active call. |
| `@comptime if (true) { missing() }` | Reject the unresolved name. |
| `@comptime if (false) { let x = }` | Reject the missing expression during parsing. |
| `@comptime if (false) { define R = ready() }` | Accept. The inactive definition requires no evaluation. |
| `@comptime if (ready()) { }` | Reject the runtime test. [Explain the dependency](../compiler/diagnostics.md#explaining-static-conditions). |
| `@comptime if (1u32) { }` | Reject the integer even though its value is known. |
| `@comptime if (true) { } else if (ready()) { }` | Parse the second test and skip its evaluation. |
| `let x = @comptime if (false) { 1u32 }` | Reject the missing fallback under the expression proposal. |

**Open questions.** The examples use expression-only tests and ordinary block scope. Header bindings, conditional declarations at module scope and visibility beyond a selected block need separate rules. A possible future `@comptime for` would require static expansion. A loop unrolling hint alone cannot supply that guarantee.

## One function, two contexts

```text
@comptime
fn group_count(size: u32, group_size: u32) -> u32
contract {
    requires group_size > 0u32
}
algorithm {
    let q = size / group_size
    let r = size % group_size
    return q + u32(r != 0u32)
}

define GROUP_X = group_count(3840u32, 16u32)
define GROUP_Y = group_count(2160u32, 16u32)

fn dispatch_width() -> u32 {
    let dynamic_x = group_count(read_width(), 16u32)
    dynamic_x
}
```

The definitions evaluate to 240 and 135. The local `q` and `r` live inside the evaluator's invocation and obtain their values from its arguments. Neither declaration asks an ordinary runtime binding to satisfy a `define` initializer.

The example assumes unsigned quotient and remainder, an explicit [Boolean conversion](type-system.md#boolean-type) that maps false to zero and true to one, and a runtime `read_width()` that returns `u32`. These spellings and the conversion policy are provisional.

**Design direction.** A function marked `@comptime` can run in either context when its types and operations permit it. The local `dynamic_x` is legal. Moving it to file scope would require a constant initializer and fail at `read_width()`.

| Call site (each `let` is local) | Expected outcome |
| --- | --- |
| `define X = group_count(17u32, 16u32)` | Must evaluate to 2 |
| `let x = group_count(17u32, 16u32)` | May fold to 2 or execute at runtime |
| `let x = group_count(read_width(), 16u32)` | Runtime call is legal |
| `define X = group_count(read_width(), 16u32)` | Error at the runtime input |
| `define X = group_count(17u32, 0u32)` | Error at the failed precondition, before division |

## Why the formula matters

The usual ceiling-division shortcut `(size + group_size - 1) / group_size` can overflow before division. With 32-bit wrapping arithmetic, a size of 4,294,967,295 and a group size of 16 would produce zero. Dividing first and adding one only for a nonzero remainder gives 268,435,456.

| Size | Group size | Expected groups |
| ---: | ---: | ---: |
| 0 | 16 | 0 |
| 1 | 16 | 1 |
| 16 | 16 | 1 |
| 17 | 16 | 2 |
| 3840 | 16 | 240 |
| 2160 | 16 | 135 |
| 4294967295 | 16 | 268435456 |
| 4294967295 | 1 | 4294967295 |

For positive group sizes, the correction cannot overflow. If the quotient is already the largest possible unsigned value, the divisor was one and the remainder is zero.

## Required evaluation sites

Require a value in the current lexical environment for each active `define` initializer, file-scope `let` or `var` initializer, reached `@comptime if` test and attribute argument. Apply the same rule to compile-time assertions, constant generic arguments and static array lengths as those features are introduced. A missing definition, unavailable function body or runtime dependency must produce a diagnostic. Do not retry at runtime or use a later declaration to repair an earlier use.

See [initialization and forward references](scope-and-visibility.md#global-initialization) for a call that type-checks against a signature but cannot initialize a global object.

## Evaluation contract

The evaluator must use AL's operand widths, signedness, overflow policies, and shift semantics. A successful required evaluation and a runtime execution of the same defined operation on the same inputs must agree for the same target configuration. The optimization mode cannot change this result.

```text
define WRAPPED = 255u8 + 1u8                  # 0u8
define CAPPED  = add.saturate(255u8, 1u8)     # 255u8
define SHIFTED = 1u32 </ 32u32                # 1u32
define CLAMPED = lshift.clamp(1u32, 32u32)    # 0u32
```

A cross-compiler must evaluate a target layout query using the target's layout. If that information is required and unavailable at a definition, ASC should identify the missing fact. The host's native type width cannot supply the answer by accident.

[Target queries](integer-types.md#target-queries) can initialize a Boolean `define` for static selection. Keep the target and its feature set among the dependencies. For [integer casts](conversions.md#integer-conversion-policies) use the full source value and the final destination range. A [bitcast](conversions.md#scalar-bitcast) must preserve logical bits even if the host would canonicalize a floating-point NaN.

Use the [effective arithmetic contract](arithmetic-contracts.md#strict-defaults) at each operation. In particular, the [4097 example](arithmetic-contracts.md#fused-multiply-add) must distinguish separate rounding from explicit fusion during constant evaluation.

For [text constants](text.md#construction-and-conversion), preserve the literal's scalar sequence and encoding. An evaluator that supports normalization or grapheme segmentation must share the runtime's Unicode rules.

## Proposed implementation sequence

1. **Typed expressions.** Evaluate literals, prior definitions, and a small documented set of total integer operations. Keep the result type and source span. Reject unsupported required expressions with a diagnostic.
2. **Function calls.** Bind constant arguments, check preconditions, evaluate supported local expressions, and retain a call trace for failures. Exclude runtime I/O, mutable external state, and nondeterministic inputs.
3. **Tooling.** Expose results through ASIL. Cache entries can include the function revision, typed arguments, dependent definitions, and any relevant target properties. Discard stale entries when any dependency changes.
4. **Reference execution.** Consider sharing arithmetic implementations with an ASIL evaluator or AIR-H interpreter. Compare folded and runtime results across supported targets.

A first implementation can stop after step 1. The function example describes the behavior to test once step 2 is available.

## Failure modes and open questions

- Required evaluation failures in active code must be reported even if the declaration goes unused. A missed optional optimization alone should leave a valid runtime program intact.
- Is a separate compile-time-only function attribute useful for functions whose types also permit runtime execution?
- Which control-flow and recursion constructs should be allowed, and how should an evaluation budget be specified? A required evaluation that exceeds its budget needs a distinct diagnostic.
- Which paths through ordinary runtime control flow in an attributed function must the evaluator support? Static conditionals follow the selection rules above.
