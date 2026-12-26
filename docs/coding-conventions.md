# Astra Language Coding Conventions

[Project overview](../README.md) · [Identifier grammar](language/identifiers.md) · [Scopes](language/scope-and-visibility.md) · [Attributes](language/attributes.md)

**Style guide.** These conventions help readers identify a symbol's role before opening its definition. A formatter can normalize whitespace, and a linter can suggest names. A style preference alone cannot change lookup, overload selection or the validity of an AL program.

## Names by semantic role

| Role | Preferred form | Examples |
| --- | --- | --- |
| Module path | Lowercase segments, `snake_case` for multiple words | `graphics.renderer`, `graphics.mesh_shader` |
| Module alias | `snake_case` | `renderer`, `curr_renderer` |
| Numeric constant | `UPPER_SNAKE_CASE` | `MAX_GROUP_SIZE` |
| Boolean build setting | `UPPER_SNAKE_CASE` | `HAS_FP16`, `ENABLE_RAY_TRACING` |
| String constant | `UPPER_SNAKE_CASE` | `DRIVER_VERSION` |
| Named attribute descriptor | `UPPER_SNAKE_CASE` | `PRECISE_FP` |
| Type or transparent type alias | `PascalCase` | `RenderContext`, `VertexIndex` |
| Generic type parameter | Short uppercase letter or `PascalCase` | `T`, `ElementType` |
| Compile-time dimension | Uppercase mathematical name | `M`, `N`, `K` |
| Function | `snake_case` | `calculate_size` |
| Function parameter | `snake_case` | `group_count` |
| Local variable | `snake_case` | `vertex_count` |
| Global object, mutable or immutable | `snake_case` | `device_context` |
| Structure member | `snake_case` | `buffer_size` |
| Enumeration type | `PascalCase` | `ShaderStage` |
| Enumeration member | `PascalCase` | `Vertex`, `Fragment` |
| Attribute name | `snake_case` after `@` | `@comptime`, `@shadow` |
| Intrinsic | `snake_case` | `bitcast`, `dbg_brk` |

Names for future constructs illustrate style only. Familiar matrix notation such as `A`, `B` and `C` is appropriate when it lets the reader match an equation to a kernel. Use descriptive names outside that context. Prefer `snake_case` in new AL examples. A name such as `vertexCount` remains a valid identifier.

Choose the style of a [definition](language/definitions.md) from what the name denotes. A linter can use the ASIL symbol kind instead of guessing from the keyword.

```text
define MAX_THREAD_COUNT = 1024u32
define HAS_U24 = target.supports_uint(24)
define DRIVER_VERSION = "1.0"
define PRECISE_FP = arithmetic(contract_fma = off)
define renderer = graphics.renderer
```

The last line assumes that `graphics.renderer` is already visible. A [module alias](language/scope-and-visibility.md#module-qualification-and-aliases) follows module naming even though it also uses `define`.

## A complete file

```text
@file(arithmetic(round = nearest_even))

module graphics.geometry

define DEFAULT_GROUP_SIZE = 32u32
define PRECISE_FP = arithmetic(contract_fma = off)
define geometry = graphics.geometry

type VertexIndex = u32

var vertex_count: u32 = 0u32

fn set_vertex_count(vertex_count: u32) -> unit {
    geometry.vertex_count = vertex_count
}

@PRECISE_FP
fn transform_depth(value: f32, scale: f32, offset: f32) -> f32 {
    value * scale + offset
}
```

The parameter in `set_vertex_count` hides the global object. Qualifying the assignment makes the write visible. The descriptor on `transform_depth` supplies one field and leaves the file's rounding mode intact.

## Source layout and intent

- Place the optional `@file` header before `module`. Follow the module name with imports and define aliases after their targets are visible.
- Keep constants and descriptors before their first use. Group related functions by purpose. Ordinary functions can call one another in either textual order.
- Use four spaces for each block level in examples. Keep a single space around binary operators and after a type annotation's colon. Break long argument lists at argument boundaries.
- Prefer one ordinary statement per line. Use `;` between statements that share a line. An optional trailing separator preserves the [block result](language/statement-termination.md#block-values). Write `unit` explicitly when that is the intended result.
- Break after a binary operator or group the expression in parentheses. Prefer a leading `.` for a long member chain. Keep a call's opening `(` with the callee and start a returned value on the `return` line.
- Mirror the [parameter mode](language/functions.md#parameter-modes) at calls. Spell `ref input` and `ref mut output`. Give borrowed storage a name when the loan must cross a [full expression](language/temporary-objects.md#where-cleanup-happens).
- Keep `@` adjacent to its attribute name. Use `{}` for an intentionally empty body.
- Write [ranges](language/control-flow.md#range-loops) compactly, as in `0usz..<count` or `0u8..=255u8`. Keep each range token intact. Whitespace around it is a style choice.
- Keep the space between a closing generic bracket and assignment in `let item: Box<i32> = value`. Removing it changes the tokens under [maximal munch](language/lexical-structure.md#maximal-munch).
- Use `#` for a line comment. Explain a constraint such as an exact reduction order or a target limit when the code alone cannot convey it.
- Use an explicit suffix when the exact type matters to a reader or to overload selection. Make numerical conversions and bit reinterpretation easy to distinguish.
- Prefer a fresh name when two values remain relevant. Use `@shadow` on a single eligible inner binding when the new value takes over the same role.
- Put common arithmetic settings on the narrowest shared scope. Keep exceptions near the operations that need them.

## Tooling boundaries

| Example | Responsible tool | Expected behavior |
| --- | --- | --- |
| `let vertexCount = 1u32` | Linter | May suggest `vertex_count` |
| `define max_size = 8u32` | Linter | May suggest `MAX_SIZE` for the number |
| `define renderer = graphics.renderer` | Linter | Keep the lowercase alias |
| `@shadow let MAX_SIZE = 1u32` hiding a constant | ASC | Reject regardless of spelling or lint settings |
| `@unroll(factor = 4) var count = 0u32` | ASC | Reject the target kind |
| `let tmp$value = 1u32` | ASC | Reject the reserved character |

A rename tool should resolve the binding, check for collisions and update qualified references before offering a change. Formatting should preserve lexical and [statement boundaries](compiler/line-boundaries.md#editing-and-recovery), grouping and exported names.
