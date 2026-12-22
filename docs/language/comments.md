# Comments

[APL overview](../../README.md) · [Lexical structure](lexical-structure.md) · [Identifiers](identifiers.md)

AL uses `#` for a line comment and the mirrored pair `#$` and `$#` for a block comment. This keeps `/` available for division and shifts, and `@` available for attributes.

```text
# Extract the page number.
let page = address /> 12u32

#$
    This section is temporarily disabled.
    #$ The inner note belongs to the original example. $#
    let offset = address & 0xFFFu32
$#

#@comptime
fn example() -> u32 { return 1u32 }
```

The line containing `#@comptime` is a comment. The function has no active attribute.

## Scanning rules

**Design direction.** A line comment consumes the rest of its line or ends at the end of the file. A block comment ends at the matching `$#`. The working design allows nested blocks. Delimiters consume two characters without overlap.

| Current state | Input | Action |
| --- | --- | --- |
| Code | `#$` | Start a block at depth 1 |
| Code | Any other `#` | Start a line comment |
| Code | `$#` | Report an unmatched closer under the proposed diagnostic policy |
| Line | Anything before a line break | Ignore it, including block delimiters |
| Line | Line break or end of file | Return to code and preserve the line boundary |
| Block | `#$` | Increase depth by one |
| Block | `$#` | Decrease depth by one and return to code at zero |
| Block | LF or CRLF at any depth | Preserve a [line boundary](statement-termination.md#comments-and-source-boundaries) for the next significant token |
| Block | Any other character | Continue scanning and track source locations |
| Block | End of file | Report an unterminated block |
| String literal | Comment punctuation | Apply the literal's rules |

The block scanner sees raw text. A single `#` inside a block does not start a line comment. Quotes inside a block do not protect a `$#` sequence. This permits unmatched quotes in prose and has one practical consequence for editors.

## Choosing how to disable code

```text
let closer = "$#"
```

The line above is valid as far as comment scanning is concerned. Wrapping it in a block comment would end the block inside the quoted text. A safe editor action for arbitrary selections is to prefix each selected line with `# `, including the space. That space also prevents a line beginning with a dollar sign from opening a block.

## Test cases

| Source | Expected behavior |
| --- | --- |
| `#` at end of file | Complete line comment |
| `#@inline` | Complete line comment |
| `# $100` | Complete line comment |
| `#$100` at end of file | Unterminated block |
| `#$$#` | Empty block |
| `#$#` at end of file | Unterminated block. The opening dollar cannot be reused |
| `#$ outer #$ inner $# end $#` | One balanced block with maximum depth 2 |
| `# #$ ignored` | One line comment with no block opened |
| `left#$$#right` | Two separate identifiers |
| `"#$ text $#"` | One string literal |

## Documentation comments

**Proposal.** Treat consecutive `##` lines as documentation for a following declaration. The scanner can retain the text and its source range for ASIL and editor tools. Type checking must derive obligations from the declaration and its contract. Prose alone cannot establish a precondition.

```text
## Return the virtual page number for a 4 KiB page.
## @param address Byte address.
@comptime
fn page_number(address: u32) -> u32 {
    return address /> 12u32
}
```

**Open questions.** Define how blank lines and attributes affect documentation attachment and whether implementations should impose a nesting depth limit. A scanner that imposes a limit must report it before its counter overflows.
