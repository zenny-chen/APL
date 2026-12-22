# Compile-time definitions

[APL overview](../../README.md) · [Type system](type-system.md) · [Compile-time evaluation](compile-time-evaluation.md)

**Design direction.** A `define` declaration binds a name to an immutable, typed value. ASC must be able to compute the initializer at the point of definition. If it cannot, the declaration is ill-formed. An implementation may defer its internal work only if it preserves these visibility rules and diagnoses invalid definitions even when unused. A declaration inside an inactive [static branch](compile-time-evaluation.md#static-conditional-compilation) is excluded from that configuration.

## Example

```text
define PAGE_SHIFT: u32 = 12u32
define PAGE_SIZE = 1u32 </ PAGE_SHIFT
define PAGE_MASK = sub.wrap(PAGE_SIZE, 1u32)

let address = read_address()
let page = address /> PAGE_SHIFT
let offset = address & PAGE_MASK
```

Read the last three bindings as function locals. Assume `read_address()` returns a runtime `u32`. The compiler can determine all three definitions before the address is available.

| Name | Type | Value | Direct dependency |
| --- | --- | ---: | --- |
| `PAGE_SHIFT` | `u32` | 12 | None |
| `PAGE_SIZE` | `u32` | 4,096 | `PAGE_SHIFT` |
| `PAGE_MASK` | `u32` | 4,095 | `PAGE_SIZE` |

Given address `0x12345ABCu32`, the example produces page `0x12345u32` and offset `0xABCu32`. Changing the shift to 13 requires recomputing the size and mask and revisiting code that consumed them.

## Proposed syntax

```ebnf
definition = "define", identifier, [ ":", type ], "=", expression ;
```

Apply the common [statement boundaries](statement-termination.md#statement-boundaries) after this production. The annotation constrains the initializer. Without it, ASC infers a static type from the expression. The examples use explicit suffixes where a literal default would otherwise affect the outcome.

### Value semantics

```text
define SIZE = 2u32 + 3u32
let result = SIZE * 4u32
```

`SIZE` has value 5. The result is 20. The compiler parses the initializer once as an expression. No expansion can change how the use site groups its operators.

A definition follows ordinary lexical scope and visibility. It does not introduce a mutable cell or a source-level address. A backend may still materialize a value in a literal pool. The initial design needs no separate textual macro expansion phase.

### Compile-time entities

A `define` may also bind an [attribute descriptor](attributes.md#named-descriptors) or [module alias](scope-and-visibility.md#module-qualification-and-aliases). Resolve each at the declaration. Neither has a runtime address or a forward declaration. A visible `define` cannot be shadowed, even by a parameter or an explicit `@shadow` binding. [Naming](../coding-conventions.md#names-by-semantic-role) follows the entity's role.

### Definition order

```text
define A = B + 1u32     # Error here if B has no earlier visible definition
define B = 100u32
```

Even if a symbol index has already found the later declaration, `B` is unavailable to this initializer. A compiler must also reject a definition that depends on itself. An imported definition can participate once the import has made its typed value available.

### Explicit conversion and target queries

```text
define SIZE = u8(256u32)                     # 0u8
define HAS_U24 = target.supports_uint(24)    # bool
```

[Explicit wrapping](conversions.md#integer-conversion-policies) produces the same value on all targets. The [width query](integer-types.md#target-queries) can differ across devices. Both definitions are available to later static conditions.

### Negative tests

Each row is an independent test. Assume `read_clock()` obtains a runtime value.

| Input | Expected diagnostic |
| --- | --- |
| `define NOW = read_clock()` | The initializer requires a runtime operation |
| `define NEXT = NEXT + 1u32` | No previous binding exists and the initializer refers to itself |
| `define SIZE: u8 = 256u32` | Error. Implicit narrowing is forbidden |
| `define COUNT = 4u32` followed by `COUNT = 5u32` | A definition cannot be reassigned |
| `define EMPTY` | An initializer is required |

An invalid definition never falls back to a runtime variable. A diagnostic should point to the expression that blocked evaluation and identify the enclosing definition.

## Proposed ASIL view

A consumer that needs the value should not have to parse the initializer. For example, a compact response for `PAGE_MASK` might contain the following fields.

```json
{
  "id": "C2048",
  "revision": 42,
  "kind": "define",
  "name": "PAGE_MASK",
  "type": "u32",
  "value": 4095,
  "dependencies": ["C2047"]
}
```

Here `C2047` identifies `PAGE_SIZE` in the same snapshot. An editor can ask separately for the source expression or the transitive dependency chain. AIR can carry the typed constant directly, retaining a source mapping for diagnostics.

## Open questions

- How should a generic body express a definition that depends on an as-yet unknown shape? The strict definition-site rule currently excludes unresolved values.
- Should module exports of target-dependent definitions carry a target profile in their semantic identity?
