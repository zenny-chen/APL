# Lexical structure

[APL overview](../../README.md) · [Identifiers](identifiers.md) · [Comments](comments.md) · [Operators](operators.md)

**Design draft.** The scanner should produce the same token stream for a file before and after the IDE loads its imports. It may track lexical state, such as whether it is inside a block comment. It should never need to ask whether a name denotes a type.

## Reading these notes

The language notes describe a language under design. **Design direction** records the behavior the examples aim to preserve. **Proposal** marks a choice that still needs review. **Open questions** identify cases for which the examples do not establish a rule. Code fragments are test inputs for a future front end.

## Design direction

Keep angle brackets available for generics and comparisons. Use separate spellings for shifts. Reserve the hash sign for comments and keep the dollar sign out of user identifiers. Parse a [definition](definitions.md) as a declaration with an expression, without rewriting the source text.

Consider a type followed by an assignment and a separate expression.

```text
let input: Buffer<Vector<u32>> = load()
let page = address /> 12u32
```

The nested type ends in two single `>` tokens. The expression has one `/>` token. Neither choice depends on whether `Vector` or `address` has already been declared.

## Proposal for the first scanner

Scan a [validated UTF-8 snapshot](../compiler/source-encoding.md). Use ASCII for the first identifier grammar. Keep byte ranges for tokens and comments so a diagnostic can point to the original input. Treat LF and CRLF as one line break each. Preserve line breaks until the parser has a rule for continuing expressions across lines.

| Family | Sample input | Scanner output or action |
| --- | --- | --- |
| Words | `define WIDTH` | Recognize the complete word before testing for a keyword |
| Literals | `16u32`, `0xFFu8` | Preserve the digits, radix, and suffix for type checking |
| Delimiters | `( ) [ ] { } , :` | Keep each delimiter separate |
| Generic or comparison | `<`, `>` | Leave the role of each angle bracket to the parser |
| Shift | `</`, `/>` | Form one shift token when adjacent |
| Header separator | `;` | Separate a [header binding](control-flow.md#header-syntax) from its test or delimit the three parts of a `for` header |
| Range | `..<`, `..=` | Preserve exclusive and inclusive endpoints for [loops](control-flow.md#range-loops), cases and [value contracts](range-contracts.md) |
| Logical and bitwise | `!`, `!=`, `&&`, `&` | Recognize adjacent multi-character spellings before their prefixes |
| Optional and matching | `T?`, `a ?? b`, `some(v) => v` | Recognize `?`, `??` and `=>` as distinct tokens |
| Function result | `fn(i32) -> bool` | Recognize the adjacent `->` as one token |
| Capture list | `fn[copy x]` | Keep the brackets separate from the words |
| Attribute | `@comptime` | Emit `@` followed by the word `comptime` |
| Comments | `#`, `#$`, `$#` | Follow the [comment states](comments.md#scanning-rules) |
| Text literals | `'x'`, `"x"`, `u16"x"` | Produce a scalar, UTF-8 string or UTF-16 string token according to the [literal spelling](text.md#literals) |
| Quoted text | `"#$"` | Delimiters inside the literal have no comment effect |

Recognize the adjacent prefix in `u16"x"` before committing to the word `u16`. The input `u16 "x"` contains two tokens. Comments cannot bridge a prefix and a quote. Text inside quotes follows literal rules, including escaped delimiters.

Within a lexical state, pick the longest recognized spelling. This table covers the examples. It leaves the full punctuation, literal, and keyword inventories open. In particular, the README uses words such as `algorithm` and `schedule` whose status as reserved or contextual keywords needs a grammar decision.

## Maximal munch

**Design direction.** At each position, consume the longest valid token in the current lexical state. Token boundaries depend only on the source and lexical state. Neither the parser's expectations nor symbol lookup can split a token or join separated tokens.

In code, adjacent `>=` and `<=` always form single comparison tokens. To close a generic argument list immediately before assignment, separate `>` from `=` with whitespace. A comment also separates tokens. In `>>=`, the first `>` stands alone because AL uses `/>` for right shift and has no `>>` or `>>=` token. The next scan consumes `>=`.

| Input | Significant tokens | Interpretation |
| --- | --- | --- |
| `i32??` | `i32 ??` | Reject in a type position. Use [explicit nesting](optional.md#matching-and-defaults). |
| `Optional<i32?>` | `Optional < i32 ? >` | An optional containing an optional |
| `a??b` | `a ?? b` | Short-circuit default |
| `a>=b` | `a >= b` | Greater than or equal |
| `a<=b` | `a <= b` | Less than or equal |
| `Value<a>=b` | `Value < a >= b` | No separate generic closer and assignment |
| `Value<a> = b` | `Value < a > = b` | Separate closer and assignment in a declaration |
| `Value<Value<i32>>=b` | `Value < Value < i32 > >= b` | The outer closer is missing in a type position |
| `Value<Value<i32>> = b` | `Value < Value < i32 > > = b` | Two closers followed by assignment |
| `a>#$$#=b` | `a > = b` | A block comment separates the tokens |

The scanner succeeds on `let x: Value<i32>=b`. The parser expects `>` after `i32` and encounters `>=`. ASC can [suggest a space](../compiler/diagnostics.md#one-error-two-views) at this location. An editor must preserve the boundary when formatting valid code. Removing the space from `> =` changes the token stream.

### Token boundary tests

In this table, spaces in the output column separate tokens. Comments are omitted from that column.

| Input | Significant tokens | Reason |
| --- | --- | --- |
| `defineX` | `defineX` | A keyword prefix does not split a word |
| `T<U<V>>` | `T < U < V > >` | There is no shift token spelled `>>` |
| `x</2u32` | `x </ 2u32` | Adjacent left shift |
| `x/>2u32` | `x /> 2u32` | Adjacent right shift |
| `a#$$#b` | `a b` | An empty comment separates two words |
| `a<#$$#/b` | `a < / b` | Removing a comment cannot manufacture a shift |
| `fn()->unit` | `fn ( ) -> unit` | The return arrow is one token |
| `fn[ref mut x]()` | `fn [ ref mut x ] ( )` | An [explicit capture](closures.md#capture-lists) precedes the parameters |
| `@comptime fn f()` | `@ comptime fn f ( )` | Attribute followed by a declaration |
| `12sz` | `12sz` | Signed [size literal](integer-types.md#literal-checks) |
| `4usz` | `4usz` | Unsigned size literal |
| `x.narrow<UInt<24>>()` | `x . narrow < UInt < 24 > > ( )` | Two generic closers before the call |
| `@if_enabled(X)` | `@ if_enabled ( X )` | The parser recognizes a conditional chain |
| `0u8..=255u8` | `0u8 ..= 255u8` | The inclusive bound stays `255u8` |
| `0..<K` | `0 ..< K` | Recognize `..<` before consuming any dot as part of a number |

When `..<` or `..=` immediately follows an integer, end the integer before the first dot and emit one range token. Keep the written endpoint intact. The scanner never converts a closed upper bound to its successor.

The scanner can succeed on a sequence the grammar later rejects. For example, the separated `<` and `/` above need not form a valid expression.

The scanner emits the same comma token for `f(x, y)`, `(x, y)`, `let (x, y) = pair` and `case 1u32, 2u32 => { }`. The parser recognizes argument lists, [tuple expressions and binding patterns](expressions.md#grouping-and-construction), and [case alternatives](control-flow.md#switch-and-match). No production gives comma a sequencing role.

## Open questions for the parser

- **Generic calls.** Both readings of `a<b>(c)` begin with the same tokens. Decide whether to restrict comparison chains, give explicit type application a distinct spelling, or specify another syntactic rule.
- **Line boundaries.** Decide whether a line break inside a block comment can end a statement. Keeping the original line breaks allows this decision to stay in the parser.
- **Literals.** Specify escapes, digit separators, diagnostics for unknown suffixes, and the remaining ambiguity between a number and member access.
