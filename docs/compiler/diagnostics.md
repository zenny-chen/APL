# ASC diagnostics

[ASC overview](../../README.md#asc-compiler) · [Maximal munch](../language/lexical-structure.md#maximal-munch) · [Static conditional compilation](../language/compile-time-evaluation.md#static-conditional-compilation)

**Design outlook.** ASC should tell a programmer what failed, show the smallest useful source range and offer a concrete repair when the evidence supports one. The command line, IDE and AI agents should share a diagnostic record for the same source revision and build configuration. The codes, fields and examples below are proposals.

## One error, two views

Consider a file whose first line is `let x: Value<i32>=b`. The scanner correctly produces a single `>=` token. In this type annotation the parser expects a closing `>`. It has enough context to suggest a repair without changing the token stream.

```text
error[E1024]: expected '>' to close generic arguments, found '>='
 --> example.al:1:17
  |
1 | let x: Value<i32>=b
  |                 ^^
  |
help: separate the closing '>' from '='
  | let x: Value<i32> = b
```

A tool can consume the same finding without parsing the message.

```json
{
  "code": "E1024",
  "severity": "error",
  "stage": "parser",
  "message": "expected '>' to close generic arguments, found '>='",
  "source": { "file": "example.al", "revision": 42 },
  "span": { "startByte": 16, "endByte": 18 },
  "expected": [">"],
  "actual": ">=",
  "fixes": [
    {
      "title": "Separate the closing '>' from '='",
      "confidence": "high",
      "edits": [
        {
          "startByte": 16,
          "endByte": 18,
          "original": ">=",
          "replacement": "> = "
        }
      ]
    }
  ]
}
```

Ranges use zero-based UTF-8 byte offsets with an exclusive end in the [validated source snapshot](source-encoding.md#a-diagnostic-across-encodings). The terminal prints one-based lines and columns. An IDE adapter converts offsets against the same snapshot into its client's position encoding. The code identifies the diagnostic across translations. A client should use structured fields for logic and reserve the message for display.

### Repair and revalidation

1. Check that the source revision and original bytes still match. If either changed, request a fresh diagnostic.
2. Preview the edit. The parser can recover for further diagnostics while keeping the original source intact.
3. Apply the chosen edit and scan the changed region again. The corrected declaration now has separate `>` and `=` tokens.
4. Reparse and recheck affected declarations. The syntax error should disappear. A missing declaration of `Value` or `b` may still need attention.

For `let x: Value<Value<i32>>=b`, only the final `>=` needs repair. For `if (a>=b) { }`, the comparison is already valid. A global replacement would damage valid code. When the intended meaning is unclear, ASC should explain the alternatives and omit an automatic edit.

## Statement boundaries

Use the [line-boundary decision](line-boundaries.md#decision-procedure) to explain why an item ended or what it still needs. For a missing separator, point to the first token of the next item.

```text
let a = 10i32 let b = 20i32
              ^^^
error: expected a statement separator before 'let'
help: insert a newline or ';'
```

For an apparent continuation that actually parses as another statement, distinguish a valid parse from an unused result.

```text
let result = a
             - b

warning: unused expression '-b'
note: the previous declaration ends after 'a'
help: move '-' to the preceding line or parenthesize the full expression
```

Issue this advisory only when the separate expression has an unused result and no relevant effects. Never silently join it. A bare `return` followed on another line by `calculate()` warrants a missing-result error in a function returning `i32`. Explain that `return (` keeps a returned expression open.

| Input | Evidence and recovery |
| --- | --- |
| `let n = { x + }` | Point to the missing operand after `+`. Keep `}` for block recovery. |
| `let n =` at EOF | Expect an initializer. Leave the incomplete declaration available to the IDE. |
| `while (pending());` | Point to the unexpected separator. Suggest `{}` only for an intentional empty body. |
| `let x = 1i32;;` | Point to the second separator and offer to remove it. |
| `if (let ok = ready() ok) {}` | Require the header separator before the test. A newline cannot replace it. |
| `let x: unit = { 42i32; }` | Explain that the block still yields `i32`. Suggest an explicit final `unit` if intentional. |

## Explaining static conditions

```text
@if_enabled(ready()) {
    submit_device(packet)
}
```

Assume `ready()` reads a device register and returns `bool`. The type is correct. The value becomes available only at runtime.

```text
error: this static condition requires a compile-time value
  |
1 | @if_enabled(ready()) {
  |             ^^^^^^^
note: ready() reads a device register at runtime
help: use an ordinary 'if' for a runtime decision, or use a
      build-time Boolean to select a device implementation
```

ASC should preserve the dependency trace from the required expression to the first runtime input. A related source range can point to the register read. Replacing `@if_enabled` with `if` changes the program's obligations, so the two suggestions require a design choice.

A syntax error inside an inactive branch still belongs in the build diagnostics. An unresolved name there does not. An IDE may check another configuration separately and label its findings with the configuration that activated the code.

## Control targets and evaluation failures

```text
while (pending()) {
    switch (opcode) {
        case 0u32 => {
            process()
            break
        }
        default => { retry() }
    }
}
```

```text
warning: 'break' exits the enclosing while loop
note: switch arms finish automatically
help: remove 'break' to resume after the switch
```

Point to the actual loop header, even across nested switches. An IDE can highlight the resolved target and the [cleanup path](../language/defer.md#cleanup-order) when the cursor rests on a transfer. With no enclosing loop this is an error. A labeled transfer to a sibling, a duplicate active label or a `continue` to a plain block is also an error. Show the competing or invalid target where possible.

For required evaluation, identify the request site, the dependency or failing precondition and the evaluator call chain. Distinguish a runtime input from a mutable evaluator local in a static test. For the latter, suggest an ordinary `if` inside the evaluation. For [resource limits](loop-expansion.md#resource-limits), show the budget, consumption, nested source locations and whether a smaller factor would preserve legality. Never suggest partial expansion for a required constant index.

## Integer truncation in array indices

[Array access](../language/arrays.md#index-values) uses the value produced by AL. The optional truncation warning explains how source code arrived at that value. Keep three decisions separate.

1. Check literal representability in the type fixed by its suffix or permitted context. Reject `256u8` even inside a cast or an optional lookup. A smaller target size never silently wraps an oversized literal.
2. Evaluate the typed expression. For an explicit integer conversion of a literal that changes its mathematical value by wrapping, an analyzer may show the original value, destination type, result and conversion span. Account for the selected target and configuration when resolving `usize`. A conversion that preserves the value needs no warning on width alone.
3. Apply the access policy to the final index. Diagnose a known invalid subscript, guard a dynamic subscript when necessary, or return `none` for an out-of-range optional lookup. Do not issue a truncation warning merely because arithmetic such as remainder, masking or wrapping addition produced a smaller result. Do not let an advisory hide a mandatory error.

Assume 256 elements and valid surrounding types.

| Source | Result | Diagnostic |
| --- | --- | --- |
| `data[u8(257u32)]` | Slot 1 | Optional truncation warning |
| `data[257u32 % 256u32]` | Slot 1 | None |
| `data[1024u32 & 255u32]` | Slot 0 | None |
| `data[255u8 + 1u8]` | Slot 0 | No index truncation warning |
| `data[300u32 % 512u32]` | Index 300 | Bounds error |
| `data[4294967297usz]` on a 32-bit size target | Invalid literal | Representability error |
| `data[usize(4294967297u64)]` on a 32-bit size target | Slot 1 | Optional truncation warning |
| Same conversion on a 64-bit size target | Index 4294967297 | Bounds error |

```text
warning: conversion of 257u32 to u8 wraps to 1
note: the resulting index 1 is valid for an array of length 256
```

Decide the advisory on the typed source before constant folding, or retain the source span, original typed operand, conversion kind and result. The first two examples can produce identical AIR constants. Reconstructing intent from the constant would misdiagnose one of them. For fixed source, target and warning settings, the result must be stable across optimization levels. Optional tracing of integer wrap is independent.

An illegal move from a fixed array needs a different diagnostic. Point to the owner and suggest [borrowing or replacement](../programming_guide/array-borrows.md).

```text
error: cannot read a noncopyable array element by value
note: the element type is Buffer<u8>
help: use get(i) for a shared borrow or get_mut(i) for a writable borrow
help: use replace(i, value) to transfer the previous owner
```

## Calls and expired storage

A diagnostic for a [mode mismatch](../language/functions.md#parameter-modes) should show the written mode, the expected parameter and any conflicting loan. For `process(ref mut [1i32, 2i32, 3i32, 4i32])`, suggest binding a writable local if mutation is intended. Never insert a copy, silently remove `mut` or select a different overload.

For a [temporary that escapes](../language/escape.md#waiting-inside-a-full-expression), join the owner site, proposed destruction and potential last use in one explanation.

```text
let event = gpu.dispatch(kernel, [1i32, 2i32].as_ptr())
event.wait()

error: the input array expires at the end of the initializer
note: dispatch retains its element view until input release
note: the next statement cannot protect the expired owner
help: bind the input before dispatch and cover every exit with a verified release
```

An automatic fix must account for address-space eligibility and failure paths. A longer-lived binding alone cannot make unmapped memory accessible.

## ASC Runtime Diagnostics

**Design direction.** AL safety obligations apply in every build. [Verification budgets](memory-verification.md#verification-budgets) affect how much ASC tries to prove. Runtime diagnostics control optional instrumentation and the detail of failure reports. Disabling instrumentation cannot remove a required check, change arithmetic or authorize an access.

| Situation | Required behavior |
| --- | --- |
| `0u8..=255u8` with no early exit | Complete [256 visits](../language/control-flow.md#full-width-iteration) without an overflow report, even with diagnostics enabled. |
| `0u8..<256u8` | Reject the literal at compile time. Suggest `0u8..=255u8` if the intent is the full byte domain. |
| One-past pointer | Allow the end cursor. Prevent a load through it. |
| `add.wrap(200u8, 100u8)` | Produce 44. Optional tracing may report the wrap. |
| Store 201 through an alias of a `0u8..=200u8` object | Diagnose a known violation or guard the dynamic store before it commits. |

For a failed [value contract](../language/range-contracts.md), identify the write site, declaration, candidate value, destination type and allowed interval. If available, include the alias origin, allocation identity and generation, byte offset and access width. For device code, attach the dispatch, workgroup and invocation identifiers. A debugger should distinguish an out-of-bounds address from a disallowed value at a valid address.

```text
error: cannot store 201u8 through 'p'
note: 'channel' requires 0u8..=200u8
note: write through 'p' would violate the destination contract
```

**Proposed CLI controls.** These names illustrate the grouping. Exact exception delivery and device reporting remain open.

| Proposed options | Additional reporting |
| --- | --- |
| `--check-bounds` | Aggregate array, pointer, value-range and integer checks |
| `--check-array-bounds`, `--check-pointer-bounds` | Index, extent, cursor and attempted footprint |
| `--check-range-bounds`, `--check-integer-bounds` | Contract and representability failures under the chosen policy |
| `--check-alignment`, `--check-initialization` | Required alignment and initialized subranges |
| `--check-lifetime`, `--check-provenance` | Owner, borrow, allocation and reuse history |
| `--check-all` | All diagnostic check groups |
| `--trace-integer-wrap` | Trace defined wrapping separately, preserving its value and control flow |

## Analysis roadmap

| Producer | Example finding | Useful evidence |
| --- | --- | --- |
| Scanner | Unterminated block comment | Opening delimiter and unmatched nesting depth |
| Parser | Missing generic closer | Expected token, actual token and a candidate edit |
| Semantic analysis | Integer used as a condition | Actual type and the scalar `bool` requirement |
| Compile-time evaluation | Runtime dependency in a required test | Evaluation trace and relevant source ranges |
| Static analysis | Possible out-of-bounds access | A feasible path, index range and array extent |
| Performance analysis | Possible divergence within a subgroup | Branch, lane-dependent input and target assumptions |
| Target validation | Workgroup exceeds a device limit | Requested size, target profile and supported limit |

Start with shared spans, diagnostic codes and parser recovery. Add semantic traces and revision-aware IDE fixes next. Later analyses can reuse the same format for related locations, symbols and target data. Distinguish required errors from advisory findings. A performance estimate should state its assumptions and remain separate from measured results.

Open decisions include code stability across releases, suppression of cascading errors, the wire format and how clients negotiate supported edits.
