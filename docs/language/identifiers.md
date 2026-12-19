# Identifiers and symbol names

[APL overview](../../README.md) · [Lexical structure](lexical-structure.md) · [Definitions](definitions.md)

**Design direction.** A user-defined AL identifier cannot contain `$` at any position. This leaves room for compiler-generated names in later representations without exposing those names as AL declarations.

## Proposed initial grammar

```ebnf
identifier       = identifier_start, { identifier_part } ;
identifier_start = ascii_letter | "_" ;
identifier_part  = identifier_start | decimal_digit ;
ascii_letter     = "A" ... "Z" | "a" ... "z" ;
decimal_digit    = "0" ... "9" ;
```

Here `...` denotes an inclusive character range. The equivalent ASCII pattern for a complete identifier is `[A-Za-z_][A-Za-z0-9_]*` with a full-string match. The scanner checks whole words against the reserved-word list separately.

| Spelling | Expected result |
| --- | --- |
| `tileWidth`, `_lane`, `u32_count` | Valid identifier forms |
| `defineCount` | One identifier, even when `define` is reserved |
| `2ndLane` | Cannot be one identifier |
| `$tmp`, `tmp$`, `my$value`, `$$` | Invalid user names |
| `"driver$entry"` | String content. The identifier restriction does not apply |
| `#$ scratch $ # notes $#` | A block comment. See [Comments](comments.md) |

The proposed scanner treats case as significant. The treatment of a lone underscore, non-ASCII identifiers, normalization, and escaped identifiers remains open. A future spelling escape should not allow a user to declare an otherwise forbidden dollar-containing name.

[Astra Language Coding Conventions](../coding-conventions.md) recommends spellings by symbol kind. [Shadowing and module qualification](scope-and-visibility.md#explicit-shadowing) are enforced independently of naming style.

## Which layer owns a name?

A source spelling, a semantic identity, a printed temporary, and a linker symbol serve different purposes.

| Layer | Example | Scope of the example |
| --- | --- | --- |
| AL | `demo.linalg.matmul` | A path with three identifiers separated by dots |
| ASIL | `F1024` at revision 42 | A handle in a semantic snapshot |
| AIR Text | `%$tmp0` | A possible spelling for a generated SSA value within a function |
| Object file | Target-specific name | A backend or explicit foreign binding chooses the external spelling |

The dollar convention in AIR Text is a proposal. In-memory AIR can give a value a numeric ID and record its origin separately. An optimizer can rename temporary values without changing their meaning. Two internal values with the same printed name in different functions can still have distinct identities.

An object writer needs to apply the destination ABI's naming rules. A private AIR name must not automatically become an exported symbol. If AL eventually supports foreign names outside its identifier grammar, an explicit string binding could keep the source name and the external spelling separate.

```text
@link_name("driver$entry")
extern fn driver_entry() -> i32
```

This binding is illustrative. The [foreign binding proposal](../compiler/calling-conventions.md#target-profiles-and-foreign-bindings) could instead record the external spelling outside the AL file. A target symbol is distinct from the [source overload key](overloading.md#what-distinguishes-declarations).

## Diagnostic example

```text
let tile$width = 16u32
        ^
The character '$' cannot occur in an AL identifier.
Suggested spelling: tile_width
```

An editor can offer the suggestion without silently renaming the declaration. It should first check whether the suggested name would collide with an existing binding.
