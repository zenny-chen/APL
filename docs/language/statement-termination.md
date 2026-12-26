# Statement termination and implicit line continuation

[Lexical structure](lexical-structure.md) · [Block expressions](expressions.md#block-expressions) · [Control flow](control-flow.md) · [ASC parsing](../compiler/line-boundaries.md)

**Design direction.** AL permits one ordinary statement per line without a semicolon. Use `;` to put several ordinary statements on one line. An optional trailing semicolon preserves the value of a final expression. Indentation has no syntactic effect. AL has no backslash continuation marker.

```text
let a = 10i32
let b = 20i32
let c = a + b
```

```text
let a = 10i32; let b = 20i32; let c = a + b;
```

Both fragments declare the same three bindings and compute `30i32` for `c`.

## Statement boundaries

| Boundary | Effect in a statement list |
| --- | --- |
| LF or CRLF | End a complete item unless a continuation rule applies. Treat CRLF as one line break. |
| `;` | End the current complete item explicitly. A following newline adds no item. |
| `}` | Finish a pending complete item, then close the enclosing block. |
| End of file | Finish the last complete file item, even without a final newline. |

These rules also cover declarations. A missing operand, required body or closing delimiter remains an error at a hard boundary. For example, `let x = a + }` is missing an operand. The closing brace cannot supply one. A semicolon after a completed line cannot start a fresh statement. Blank lines and comment-only lines never create statements.

- Reject `let a = 10i32 let b = 20i32`. There is no separator between these ordinary declarations.
- An empty block `{}` is valid. An empty statement is invalid. Reject `;`, `{ ; }`, `let a = 10i32;;`, `if (enabled);` and `while (pending());`. Write `while (pending()) {}` for an intentionally empty body.
- A complete block statement can delimit itself. `if (a) { f() } if (b) { g() }` is valid. A block inside a larger expression closes only that block. For example, `let n = { 2i32 } * 3i32` computes 6. Separate a following ordinary declaration from the complete `let` as usual.
- A matching `else` can continue an `if` or `@if_enabled` chain across a newline. A `do` body requires its trailing `while`. An unrelated block followed by a `while` starts a new loop. An explicit `;` cannot join two parts of one construct. Reject `if (ok) { f() }; else { g() }` and `do { poll() }; while (pending())`.

## Block values

On a normal exit, the last item determines the block result. A final expression supplies its value even when followed by `;`, a line break or a comment. A final declaration or assignment statement yields `unit`. An empty block yields `unit`. Use an explicit final `unit` to finish a computation for its effects.

| Source | Result |
| --- | --- |
| `{ 42i32 }` and `{ 42i32; }` | Both yield `42i32` |
| `{ let a = 10i32; let b = 20i32; a + b; }` | `30i32` |
| `{ calculate(); unit }` | Call once, then yield `unit` on normal completion |
| `{ }`, `{ unit; }` and `{ let x = 1i32; }` | `unit` |
| `let x: unit = { 42i32; }` | Type error. The initializer yields `i32`. |
| `fn answer() -> i32 { 42i32; }` | Returns `42i32` |

A trailing separator never inserts `unit` or creates another path. A path that returns, transfers control or calls a [non-returning function](unit-and-never.md#never) has no fallthrough result. Preserve the [cleanup rules](defer.md#cleanup-order) for every exit.

## When a line continues

Use the current grammatical role of a token. The following tables describe line boundaries for supported syntax. Operator typing, precedence and associativity are specified separately.

### An operand is required

After an operator in a valid prefix, infix or assignment position, read the required operand across a newline. Continue only if the next token can begin the missing part.

| Role | Tokens |
| --- | --- |
| Arithmetic | `+`, `-`, `*`, `/`, `%` |
| Prefix negation or complement | `-`, `!`, `~` |
| Bitwise | `&`, `\|`, `^` |
| Shifts | `</`, `/>` |
| Logic | `&&`, `\|\|` |
| Comparisons | `==`, `!=`, `<`, `>`, `<=`, `>=` |
| Initialization or assignment | `=` |
| Compound arithmetic assignment | `+=`, `-=`, `*=`, `/=`, `%=` |
| Compound bitwise and shift assignment | `&=`, `\|=`, `^=`, `</=`, `/>=` |
| Optional default | `??` |
| Range endpoints | `..<`, `..=` |

```text
let value =
    base +
    offset
let valid = width > 0usz &&
            height > 0usz
let page = address />
           PAGE_SHIFT
let selected = candidate ??
               fallback
let indices = 0usz..<
              buffer.count()
```

Keep a binary operator on the preceding line when a statement could otherwise end. In the following example the second line starts a separate expression. A linter can flag an unused negation.

```text
let result = a
             - b
```

Write `let result = a -` followed by `b` on the next line, or group the entire expression.

```text
let result = (
    a
    - b
)
```

### A grammatical component is required

| Context | What still has to follow |
| --- | --- |
| `:` in a type annotation | Type |
| `->` in a signature or function type | Result type |
| `=>` in a `switch` or `match` arm | Arm body |
| `,` in a list or case alternatives | Continue the enclosing list grammar. AL has no comma expression. |
| `.` after a receiver or path segment | Member or next path component |
| `let`, `var`, `define`, `type`, `fn`, `pub` | Binding, definition, signature, lambda or declaration as required by the production |
| `struct` | Named declaration or anonymous type or value body, according to context |
| `module`, `import` | Module or import path |
| `if`, `while`, `else`, `do` | Required condition, branch or body |
| `for`, `foreach`, `in` | Loop header, traversal source or body |
| `switch`, `match`, `case`, `default` | Subject, cases, pattern or arm as applicable |
| `defer` | Deferred block |
| `ref`, `ref mut` in a [parameter or argument](functions.md#parameter-modes) | Type or borrowed operand in the enclosing list |
| `static_assert` as a [static assertion](compile-time-evaluation.md#static-assertions) | Required parenthesized condition and optional message |
| `dispatch`, `over` | Entry and domain in a [domain dispatch](spmd.md#dispatch-over-a-domain) |
| Attached attribute | More attributes or its required target |

A word in this table has its stated effect only when the grammar uses it in that role. A spelling such as `over` inside an identifier or a string has no special effect. The table does not reserve additional words.

Keep `@` immediately adjacent to its attribute name. Reject a space, comment or newline between them. The arguments and the decorated item can span lines. `@file(...)` is a file header with its own placement rules. The `@label(...)` reference after a transfer follows the [same-line rule](#control-transfers).

```text
@dispatch_order(morton)
@tile(16usz, 16usz)
dispatch process_pixel over
    Range2D(
        0usz..<width,
        0usz..<height
    )
```

### Delimited lists and nested blocks

Inside grouping parentheses, parameter lists, calls, tuple expressions, brackets and recognized generic lists, line breaks act as whitespace between tokens. They cannot supply a missing comma, separator or closer. The innermost grammar controls. A nested block starts a fresh statement list, even inside a call.

```text
let result = transform(
    data,
    fn(x: i32) -> i32 {
        let y = x * 2i32
        y + 1i32
    }
)
```

The newline following `2i32` ends the local declaration. The newline between the lambda's closing brace and `)` is within the outer argument list.

A [struct](structs.md) type or declaration uses declaration boundaries between members, as in `struct { x: i32; y: i32 }`. A value initializer uses a comma-separated list, as in `struct { x = 1i32, y = 2i32 }`. Neither a newline nor `;` replaces a required comma. [Array repetition](arrays.md#repetition-and-ownership) uses an ordinary call.

### Context-dependent tokens

| Token | Complete use | Continuing use |
| --- | --- | --- |
| `<`, `>` | A generic closer can finish `type Word = UInt<24>`. | A comparison needs its right operand. A generic opener starts a list. |
| `)` | A call may finish an expression. | An `if` header needs its body. A function header can still require a result type or body. |
| `]` | Indexing may finish an expression. | A lambda capture list still needs its signature and body. |
| `}` | A complete block statement can end here. | A matching branch or a `do` tail can follow. An enclosing call can still be open. |
| `?` | The optional suffix finishes a type such as `type Maybe = i32?`. | A binding may still require an initializer. The single token `??` always needs a fallback operand. |

Preserve [maximal munch](lexical-structure.md#maximal-munch). The two closers in `ptr<ptr<i32>>` remain distinct. `Value<a>=b` still contains `>=`. A line break cannot fuse `<` and `/` into `</`. Generic-call disambiguation is a separate grammar question.

## Leading member access

Only a standalone `.` token can extend an otherwise complete expression at the start of the next line in an ordinary statement list. Require a receiver that admits member access and a valid member name. This exception cannot cross `;` or a completed control transfer. The two initializers below have the same meaning.

```text
let a = buffer.
    as_ptr().
    offset(index).
    load()

let b = buffer
    .as_ptr()
    .offset(index)
    .load()
```

Prefer the second style. A leading `(`, `[`, infix operator, assignment, `??`, `..<` or `..=` cannot reopen a complete expression. Parse a new item if possible, otherwise diagnose the unexpected token. A syntactically required continuation or an enclosing list takes precedence over this rule.

```text
let origin = {
    let tx = x /> 4u32
    let ty = y /> 4u32
    (tx </ 4u32, ty </ 4u32)
}
```

The final expression constructs the [result tuple](expressions.md#block-expressions). Attaching it to the initializer of `ty` would change the program. To invoke a value across lines, keep the opening parenthesis with the callee and wrap the arguments inside the call.

## Control transfers

The optional operand of `return` and the optional label reference of `break` or `continue` must start on the same line as the keyword. A bare transfer ends at the newline. Write `break @label("outer")` or `continue @label("outer")` to transfer to the named enclosing loop. Once a result expression has begun, its normal continuation rules apply.

```text
return (
    a + b
)
```

```text
return data
    .as_ptr()
    .offset(index)
    .load()
```

Both examples return one value. Here the line break ends the bare return.

```text
return
    calculate()
```

The call is a separate statement. Diagnose a missing result in a function that requires one. A following `@label("outer")` cannot retarget a completed transfer. Parse it as a new attribute only if it has a valid target of its own.

## Required header separators

Inside `if` and `while` with a binding, write one `;` between the binding and the Boolean test. A three-part `for` requires two. Line breaks never replace them. The rule applies at the header level even if a nested block has ordinary statement boundaries.

```text
if (let x = read(); x != 0i32) { consume(x) }
while (let item = next(); item.is_some()) { process(item.value()) }

for (var i = 0usz;
     i < count;
     i += 1usz) {
    visit(i)
}
```

The [control-flow grammar](control-flow.md#loop-forms) still rejects `for (;;)`. These separators do not create empty statements.

## Comments and source boundaries

A line comment preserves its terminating break. A nested [block comment](comments.md#scanning-rules) with one or more breaks records a break between the surrounding tokens. A comment without a break separates tokens but cannot separate two complete ordinary statements by itself. Ignore punctuation inside literals and comments when recognizing continuations.

```text
let a = 10i32 #$
    This break separates the declarations.
$# let b = 20i32

let c = a +   # The operand is still required.
    b
```

See the [ASC decision procedure](../compiler/line-boundaries.md) and [boundary diagnostics](../compiler/diagnostics.md#statement-boundaries) for implementation and recovery examples.
