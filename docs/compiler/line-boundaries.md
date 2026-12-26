# Resolving statement boundaries in ASC

[Language rules](../language/statement-termination.md) · [Scanner](../language/lexical-structure.md) · [Diagnostics](diagnostics.md#statement-boundaries) · [Boundary experiment](../../experiments/README.md#statement-boundaries)

**Implementation proposal.** Preserve line breaks while scanning. Resolve each boundary in the parser using the current production and the next significant token. The result should be independent of symbol lookup, indentation, target selection and optimization.

## Token facts

The token table can cache properties shared by all occurrences of a kind. Each occurrence also needs its source span and an indication of any intervening line break. The following C++ sketch illustrates that split.

```cpp
enum class LineContinuationKind {
    None, RequiresOperand, RequiresSyntax, ContextDependent, MemberAccess
};

struct TokenInfo {
    LineContinuationKind continuation;
    bool mayEndExpression;
    bool mayEndStatement;
};

struct Token {
    TokenKind kind;
    SourceRange location;
    bool precededByNewline;
};
```

| Kind | Examples | Use |
| --- | --- | --- |
| `None` | Literal, identifier | May finish an expression. Check the enclosing production. |
| `RequiresOperand` | `+`, `&&`, `</=`, `??` | In operator position, parse the missing operand. |
| `RequiresSyntax` | `:`, `->`, `=>` | Expect a specific grammatical component. |
| `ContextDependent` | `<`, `>`, `)`, `]`, `}`, `?` | Consult the role resolved by the active parser. |
| `MemberAccess` | `.` | After a receiver, require a member. At line start, check whether a receiver is still available. |

Scan the longest token before attaching facts. A comment never joins two tokens. Record a break across ordinary whitespace, line comments or any depth of block comment. Source spans also distinguish adjacent `@name` from `@ name` and `@#$$#name`. The latter two are invalid even without a newline. Keep original break locations for diagnostics and source-preserving edits.

## Decision procedure

Parse explicit separators and closing delimiters in their owning productions. A header consumes its required `;` tokens. A statement list accepts one optional `;` on the same line as the end of a completed item. A line break that has already ended an item leaves no pending item for a standalone `;`. Reject a separator in an empty slot. On `}` or EOF, finish a pending complete item, then validate the closer or file end. Report an incomplete operand, missing body or unmatched delimiter at that point. A separator cannot rescue an incomplete construct.

At a line break, use the following order. A continuation always checks that the next token is legal in the indicated position.

1. Find the innermost active grammar. Inside a delimited expression or list, continue its grammar across the break. Entering a nested block restores statement-list rules until that block closes.
2. In a statement list, finish a bare `return`, `break` or `continue`. If a return expression has already started, apply the ordinary expression rules to it.
3. If the current item still requires an operand, type, body or other component, parse it. For example, the comparison in `a >` requires an operand while the final `>` of `type Word = UInt<24>` completes the type.
4. Let the owning construct consume a legal continuation, such as a matching `else` or the required `while` of a `do` loop. An explicit separator ends eligibility for attachment.
5. Continue a valid receiver with a leading standalone `.`. The tokens `..<` and `..=` do not qualify. A leading `(` or `[` cannot turn a complete preceding expression into a call or subscript.
6. Otherwise finish the complete item. Check that the next token starts a legal item or closes the list. An independent expression such as `-b` may be legal and still merit a warning.

Inside a parameter or argument list, `ref` and `ref mut` require their [type or operand](../language/functions.md#parameter-modes). A `static_assert` statement requires its parenthesized condition. These use steps 1 and 3 without new separator tokens. After a complete item, record its full-expression boundary for [temporary cleanup](../language/temporary-objects.md#where-cleanup-happens). Never schedule destruction from the physical newline alone.

This procedure uses the parser's existing state and one significant token of lookahead for a line decision. It does not settle the independent [generic-call ambiguity](../language/lexical-structure.md#open-questions-for-the-parser). A raw delimiter count alone misses nested statement lists.

## Block lowering

Preserve optional separators as source information. Build the block's semantic result from its final item. `{ x }` and `{ x; }` have the same final expression. An explicit `{ x; unit }` has a distinct final expression. Do not append a synthetic empty statement after a trailing separator. Preserve the order of effects and the [cleanup path](../language/defer.md#cleanup-order) on normal and early exits.

## Editing and recovery

For incremental parsing, invalidate the boundary on each side of an edit that can change a token, a comment or a line break. Resume at a known lexical and grammatical state. Reuse an unchanged suffix only once the tokens, relevant boundaries and enclosing state agree again. A modified block-comment delimiter may require scanning well past the edited line.

A formatter must preserve both the token boundaries and the parsed grouping. Removing an optional final separator before `}` can preserve a value. Removing it between two same-line declarations or before a leading member access can change the parse. Check an edit by reparsing the affected construct. Report uncertain edits as suggestions.

| Edit | Expected result |
| --- | --- |
| Move `-` from the end of one line to the start of the next outside parentheses | End the first complete statement. Reparse the following negation. |
| Replace a space before a tuple with a line break after a complete expression | A following `(` can start a separate tuple. |
| Move a member dot from line end to line start | Preserve a valid member chain. |
| Add a line break inside `#$$#` between two ordinary declarations | The comment now supplies a boundary. |
| Remove the line break after a bare `return` | Reconsider the following expression as a possible return operand. |
| Add a line break before a second `;` | The extra separator still has no statement to terminate. |
