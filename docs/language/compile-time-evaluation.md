# Compile-time evaluation and conditional compilation

[APL overview](../../README.md#language-design-notes) · [Definitions](definitions.md) · [Control flow](control-flow.md) · [Loop expansion and budgets](../compiler/loop-expansion.md)

**Design direction.** Choosing which source participates in a build, computing a value and expanding a loop are separate decisions. These rules apply even when optimizations are disabled.

| Form | What ASC must determine | Can the selected work use runtime inputs? | Which bodies undergo semantic checks? |
| --- | --- | --- | --- |
| `if (test)` | A scalar `bool` test | Yes, in a runtime context | Both |
| `@if_enabled(test)` | The active declarations or statements for this build | Yes, subject to the surrounding context | Only the selected arm |
| `@comptime if (test)` | A static Boolean and the result or effects of the chosen path | No | Both |
| `static_assert(test)` | A compile-time `true` result | No | Every assertion in active source |
| `@comptime fn`, block or loop | The entire requested computation | No | All active code |
| `@unroll` | A loop transformation, advisory unless forced | Yes | The loop body, including any required specializations |

### Migrating earlier drafts

- If an older `@comptime if` guarded a submission with a runtime packet, write `@if_enabled(HAS_DEVICE) { submit(packet) }`. A check on the live device itself belongs in an ordinary `if`.
- If the old guard appeared after `=` and the chosen implementation used runtime data, move the choice around [whole declarations](functions.md#selecting-a-function-at-compile-time) or statements. Do not substitute `@if_enabled` into an expression.
- Keep `@comptime` for required computation. If arguments can arrive at runtime, expose an ordinary function for those calls. `define` still requires its initializer to be available at the definition.

## Static conditional compilation

`@if_enabled` introduces a structured conditional chain. The parser owns the chain, including ordinary `else`. It cannot splice tokens, part of a declaration or part of a parameter list. It has no expression form.

```ebnf
selection = "@", "if_enabled", "(", expression, ")", group,
            { "else", "@", "if_enabled", "(", expression, ")", group },
            [ "else", group ] ;
```

A group is braced. It contains file-level declarations or a local block, according to the enclosing context. There is no `@else`. For example, assume the matrix inputs are local runtime values.

```text
define HAS_TENSOR = false
define HAS_SIMD = true

@if_enabled(HAS_TENSOR) {
    tensor_matmul(a, b, out)
} else @if_enabled(HAS_SIMD) {
    simd_matmul(a, b, out)
} else {
    scalar_matmul(a, b, out)
}
```

Only `simd_matmul` needs a declaration in this build. An ordinary `if` still checks all three calls, even if ASC can erase the other two during optimization.

### Selection rules

1. Scan and parse the **entire** chain, including nested groups. Reject malformed syntax everywhere.
2. Evaluate reached tests in source order against the visible configuration. Each must yield a compile-time scalar `bool`. Stop at the first true test. Skip semantic checks and evaluation of later tests. An unavailable dependency or failed test evaluation is an error, never an implicit false.
3. Analyze the chosen group recursively. Inactive bodies introduce no names, imports, captures, type checks, generic instances, required evaluations, ownership or borrow checks, contract obligations, proofs, semantic dependencies or executable AIR.
4. When no test succeeds, take the final `else` if present. Otherwise the selection contributes nothing. Emit no runtime test for this choice.
5. Preserve the surrounding [attributes](attributes.md#calls-lambdas-and-static-selection) and evaluation requirements. Inside `@comptime` the selected work must still finish during compilation. Inside a function the active block has ordinary local scope, including cleanup on exit.

### File scope and forward calls

A selected file-level group contributes declarations directly to its enclosing scope. This includes imports, types, objects and functions. Name lookup observes the [ordinary visibility rules](scope-and-visibility.md#forward-references).

```text
define USE_DEVICE_QUEUE = false

fn submit(id: u32) -> unit {
    submit_impl(id)
}

@if_enabled(USE_DEVICE_QUEUE) {
    fn submit_impl(id: u32) -> unit { submit_device(id) }
} else {
    fn submit_impl(id: u32) -> unit { submit_host(id) }
}
```

The earlier ordinary call sees exactly one `submit_impl` signature. With the flag false only `submit_host` is needed. A second active definition with the same overload key would conflict. Moving `USE_DEVICE_QUEUE` below the selection is an error, even if a syntax index has already discovered the definition. A branch cannot supply its own enabling flag.

For a file-level type example, `@if_enabled(target.supports_uint(24)) { type Pixel = UInt<24> } else { type Pixel = u32 }` makes `Pixel` visible after the group. Record the selected type in the ASIL snapshot and in any affected ABI. A target change can invalidate both. See [configuration and reuse](../compiler/semantic-analysis.md#configuration-and-reuse).

### Contracts and configuration

Use `@requires` to state a precondition on a callable or a candidate schedule. A failed precondition affects the use or eligibility of that candidate. It cannot suppress name resolution in arbitrary code. Use `@if_enabled` around declarations that mention an unavailable type or operation. For a capability that depends on a live allocation, use an ordinary runtime guard. See [integer queries](integer-types.md#target-queries) and [atomic lowering](../compiler/atomic-lowering.md#capability-questions).

### Front-end test cases

Assume `ready()` reads a device register and returns `bool`. Assume `missing()` has no declaration. Each row stands alone.

| Input | Expected result |
| --- | --- |
| `@if_enabled(false) { missing() }` | Accept. No active call. |
| `@if_enabled(true) { missing() }` | Reject the unresolved name. |
| `@if_enabled(false) { let x = }` | Reject the missing expression during parsing. |
| `@if_enabled(false) { define R = ready() }` | Accept. No active initializer. |
| `@if_enabled(ready()) { }` | Reject the [runtime dependency](../compiler/diagnostics.md#explaining-static-conditions). |
| `@if_enabled(1u32) { }` | Reject a non-Boolean test. |
| `@if_enabled(true) { } else @if_enabled(ready()) { }` | Parse the second test and skip evaluation. |
| `let x = @if_enabled(true) { 1u32 } else { 2u32 }` | Reject selection in value position. |
| `@comptime if (false) { missing() }` | Reject. The unexecuted body still needs a valid declaration. |
| `@comptime { @if_enabled(true) { ready() } }` | Reject the device read during required evaluation. |

## Mandatory function evaluation

An `@comptime fn` must finish at compile time on every call. Its implementation and required inputs must be available at the point of use. A runtime caller may consume the computed result. No runtime call to the attributed function remains. A call that cannot be evaluated is a compile error, even if its result is discarded.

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

fn default_width() -> u32 {
    var width = group_count(17u32, 16u32)
    width
}
```

`GROUP_X` and `GROUP_Y` are 240 and 135. The runtime variable `width` starts at 2. The example uses unsigned quotient and remainder and the [proposed explicit conversion](type-system.md#boolean-type) `u32(bool)`. To accept dynamic widths, write an ordinary function for that path.

| Call site (each `let` is local) | Expected outcome |
| --- | --- |
| `define X = group_count(17u32, 16u32)` | Must evaluate to 2 |
| `let x = group_count(17u32, 16u32)` | Must evaluate to 2, even without optimization |
| `let x = group_count(read_width(), 16u32)` | Error at the runtime input |
| `define X = group_count(read_width(), 16u32)` | Same error |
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

## Blocks, conditions and loops

Apply `@comptime` to a block, `if`, `switch`, `for`, `foreach`, `while` or `do`–`while`. Evaluate the control decisions and every executed operation during compilation, including local updates, calls and [deferred cleanup](defer.md). Keep ordinary semantic checks on every active arm. Reject runtime inputs, I/O, nondeterminism and writes to runtime objects. A result cannot refer to an expired evaluator local.

### Selecting a block expression

```text
define USE_LARGE_BUFFER = true
define BUFFER_SIZE = @comptime if (USE_LARGE_BUFFER) {
    4096usz
} else {
    1024usz
}
```

The result is `4096usz`. In value position require an `else` and apply the ordinary [branch result rules](unit-and-never.md#branch-result-types). To select a runtime implementation, put `@if_enabled` around the statements or [function declarations](functions.md#selecting-a-function-at-compile-time).

### Mutable state in the evaluator

```text
@comptime
fn sum_even(n: u32) -> u32 {
    var sum = 0u32
    var i = 0u32
    while (i < n) {
        if ((i & 1u32) == 0u32) {
            sum += i
        }
        i += 1u32
    }
    sum
}

define SIX = sum_even(6u32)
define TOTAL = @comptime {
    var sum = 0usz
    for i in 0usz..<100usz {
        sum += i
    }
    sum
}
```

The evaluator computes 6 and 4950. Ordinary tests inside this invocation can read the current `var` state. Replacing the inner `if` with `@comptime if ((i & 1u32) == 0u32)` is an error. An explicit static condition needs a constant binding or expression, even inside the evaluator. A mutable cell cannot supply it. A `define` or a statically determined immutable evaluator binding can. Folding an ordinary runtime local does not make it a static binding.

An explicit `@comptime for` runs all its iterations in the evaluator. For example, this computation produces 14.

```text
@comptime
fn sum_squares() -> u32 {
    var total = 0u32
    @comptime for i in 0u32..<4u32 {
        total += i * i
    }
    total
}

define SUM_SQUARES = sum_squares()
```

Changing the body to write to a runtime output buffer fails. ASC can interpret the loop without replicating its syntax tree. For per-index specialization of runtime calls see [forced full expansion](../compiler/loop-expansion.md#constant-indices).

## Required evaluation sites

Apply point-of-use evaluation to every active `define`, file-scope `let` or `var` initializer, reached `@if_enabled` test, attribute argument and `@comptime` request. The same principle covers compile-time assertions, constant generic arguments and static lengths. A later definition cannot repair an earlier unavailable value. See [initialization and forward references](scope-and-visibility.md#global-initialization).

Report the failing dependency or precondition, or the [budget exhausted](../compiler/loop-expansion.md#resource-limits), with the call path. Required work never falls back to runtime. A failed speculative fold of an ordinary expression may leave the original computation intact.

## Static assertions

Use `static_assert(condition)` or `static_assert(condition, message)` at file scope or as a local statement. This built-in form records a required proof at the source position. It has no runtime value, callable overload set or function reference. The condition must evaluate to scalar `bool` at compile time. If supplied, the message must be a compile-time `str` even when the condition is true.

```text
type Row = Array<f32, 9>
static_assert(bytewidth(Row) == 36usz, "Unexpected row stride")

fn check_layout() -> unit {
    @align(64) var row = Row.repeat(0.0f32)
    static_assert(alignof(row) >= 64usz)
}
```

Assume a four-byte `f32` profile supporting 64-byte placement. [Static alignment](alignment.md#static-alignment-queries) requires no read of the mutable local. An assertion depending on a generic parameter is checked when the required arguments are available at instantiation. Diagnose independent errors at definition. Preserve the point-of-use visibility rules.

| Active source | Required outcome |
| --- | --- |
| `static_assert(true)` | Succeed with no runtime check, including in debug builds |
| `static_assert(false, "bad stride")` | Fail compilation with location and message |
| `static_assert(1u32)` | Reject the non-Boolean condition |
| `static_assert(runtime_flag)` | Reject an unavailable runtime value |
| `if (false) { static_assert(false) }` | Fail. The body is semantically active. |
| `@comptime if (false) { static_assert(false) }` | Fail. Evaluation skips execution but both arms are checked. |
| `@if_enabled(false) { static_assert(false) }` | Parse the disabled body and skip its semantic checks |

A false result, unavailable dependency, evaluator error or exhausted budget is a compilation error at every optimization level, including release builds. Report the assertion site, relevant computed values and any instantiation path. Runtime `assert` and `dbg_brk()` are separate future debugging facilities. Neither can discharge a static assertion.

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
