# Semantic analysis and incremental compilation

[ASC overview](../../README.md#asc-compiler) · [Visibility rules](../language/scope-and-visibility.md) · [Lexical attributes](../language/attributes.md) · [Revision experiment](../../experiments/README.md#asil-query-invalidation)

**Implementation proposal.** ASC can index the source once and reuse the result across IDE queries and compilation. An index may know more names than a program is allowed to use.

## Three questions at a use site

| Question | Meaning | Example |
| --- | --- | --- |
| Discovered? | Has the syntax index found the declaration? | A later `define N` can be available for diagnostic notes. |
| Visible? | Can this reference bind to that declaration here? | A later active function signature is eligible for an ordinary call. A later `N` is unavailable. |
| Evaluable? | Are the expression, its implementation and its dependencies available to the evaluator now? | A known signature alone cannot evaluate an earlier global initializer. |

Keep a source position, lexical scope ID and active configuration with each lookup. An ordinary call can be checked against a resolved signature before the body is analyzed. A required constant use also needs an evaluation result.

## Front-end sequence

1. Resolve [statement boundaries](line-boundaries.md), build the syntax tree and index declaration headers, body ranges and lexical parents. Preserve inactive syntax for diagnostics.
2. Resolve imports, ordered bindings and attribute descriptors as they become available. Evaluate reached [`@if_enabled` tests](../language/compile-time-evaluation.md#selection-rules) in source order. Merge active file groups into the enclosing scope. Only active declarations participate in the semantic view. Process earlier compile-time function bodies on demand when an initializer requires them.
3. Resolve active signatures, canonical types, contracts and exact overload keys. Reject duplicates across transparent declaration groups. Keep position-sensitive visibility for object references inside each body.
4. Check ordinary bodies against the resolved interfaces. Check both arms of `@comptime if` and evaluate the chosen path. Every call to an `@comptime fn` needs its body and inputs when required. Bind [forced static indices](loop-expansion.md#constant-indices) before checking dependent operations. Independent bodies can run in parallel. Track actual dependencies on constants, captures, contracts, specializations and targets.
5. Publish a consistent ASIL snapshot and lower checked operations to AIR. Later interprocedural passes can group mutually recursive functions by strongly connected component.

These stages can interleave. A later discovery cannot repair an earlier unavailable value. On a cycle in required evaluation, report the dependency path and the originating requirement. Ordinary mutual recursion alone is legal.

## Aggregate types and initializers

**Type interning.** Build the [anonymous signature](../language/structs.md#anonymous-signatures) from ordered pairs of member names and resolved types. Expand transparent aliases recursively and carry nominal declaration identities through nested fields. Intern equal signatures once per semantic context. Keep source spans and alias spellings at the use sites. A possible ASIL view is shown below.

```text
T1042 = struct { width: u32; height: u32 }
F2031 = fn(T1042) -> bool
F2032 = fn(u32, u32) -> T1042
```

`semantic.get_type("T1042")` expands the type within that snapshot. IntelliSense should show the inferred ordered signature and offer members on a value without creating a module symbol. On import, resolve nominal references and compare canonical content across tables. Recheck dependent interfaces when a public result changes field order. Track target layout and [ABI lowering](calling-conventions.md) independently of semantic identity.

**Evaluation and placement.** For a named struct, record field bindings separately from expression order. For an anonymous literal, retain that order in the type as well. Diagnostics can display both signatures and point to the first mismatching field. Avoid automatically reordering effectful initializers to silence a mismatch.

AIR-H can share a representation for [array filling](../language/arrays.md#evaluation-and-validation). Keep an ordered list of evaluated sources and a mapping from each source to its destination set. Repetition covers all slots. A prefix, singleton indices or ranges select explicit slots, with the fill value covering their complement. Validate bounds, disjointness and copy requirements. Preserve source effects even for a set with zero destinations. Track live slots for cleanup on failure.

ASC can use constant data, stores, a vector broadcast or a device fill when the representation and observable behavior permit it. A byte fill needs a valid repeated byte pattern. A generator has a separate ordered invocation contract. Prove equivalence before grouping calls or changing their order.

**Shapes, modes and placement.** Normalize fixed extents into nested [array types](../language/arrays.md#shape-and-indexing) before interning. Include ordered (passing mode, canonical type) entries in [overload keys](../language/overloading.md#asc-lookup-and-asil-queries). Track object alignment outside type identity. Check [static assertions](../language/compile-time-evaluation.md#static-assertions) using source guarantees and the target layout before optimization. A change to alignment can invalidate an assertion or schedule without changing an overload.

## Control-flow analysis

Resolve each transfer within its callable. Record the target construct, destination (exit, test, update or advance) and the scopes crossed. A switch does not push a loop target. Track the activation of each [cleanup](../language/defer.md#cleanup-order) on the path that registered it. Preserve a return value before walking cleanup edges. Use the same rules for compile-time execution, AIR generation and [IDE navigation](diagnostics.md#control-targets-and-evaluation-failures).

For an integer switch, a checker can represent individual cases and ranges as intervals of the subject type. Sort the bounds, reject overlap and test for uncovered values without enumerating the domain. Use a widened endpoint or an explicit inclusive flag at the maximal value. Make overload, ownership and branch result checks independent of any later choice of a jump table or a sequence of comparisons.

For a [multidimensional range loop](../language/ranges.md#multidimensional-domains), check the rank and bind each coordinate before checking the body. For a [dispatch](dispatch-order.md), retain any logical ordering obligation independently of the target schedule. A change in assignment order can reuse a logical search contract if the result still satisfies it. See the [separate ASIL views](../stdlib/README.md#what-asil-exposes).

## Attribute validation

A registry entry can store the attribute name, category, permitted target kinds, parameter types, evaluation phase, inheritance and repeatability rules, and incompatible fields. Check arguments at compile time. Validate each expanded descriptor at its application site. Preserve origin spans so an IDE can identify both sides of a conflict.

For an expression, a proposed `semantic.get_arithmetic_context(expression_id)` query returns its effective fields. A separate provenance view can identify the source of each field. Here is a partial response for a block that overrides only rounding.

```json
{
  "revision": 43,
  "symbol": "F2048",
  "expression": "E17",
  "partial": true,
  "effective": {
    "round": "toward_zero",
    "contract_fma": "off",
    "nan": "canonical"
  },
  "origin": {
    "round": "block",
    "contract_fma": "function",
    "nan": "language"
  }
}
```

An omitted field in a partial response is unknown. A named descriptor records only the fields authored in its definition. An effective contract includes all defaults and overrides. Preserve the difference when caching a descriptor and when comparing operations.

## AIR contract table

Intern identical resolved arithmetic contracts by content. One candidate assigns local index zero to the strict language defaults. The following sketch uses two entries. `FP1` differs only in rounding.

```text
@FP0 = strict_defaults
@FP1 = override(@FP0, round = toward_zero)

%p = mul.f32 %x, %y @FP0
%q = div.f32 %p, %z @FP1
```

A binary form can encode a function or basic-block default plus instruction overrides. On decode, each operation must recover its exact effective contract. When moving a division, splitting a block or inlining a callee, preserve that resolved contract even if the destination block has another default. Remap local indices when linking. Compare normalized content across snapshots, since table numbering can change.

For storage origins, ASIL loan summaries, target-specific alias facts and background proof invalidation, see [Pointer semantics and verification](memory-verification.md).

The [Atomic Contract Table](atomic-lowering.md#asil-and-the-atomic-contract-table) follows the same interning principle. Preserve effective ordering, scope and effect fields. Keep per-use evidence in [optimization reports](atomic-optimization.md#semantic-queries-and-reports).

## Configuration and reuse

Possible ASC options include `--fp-model=strict`, `--fp-model=balanced`, `--fp-model=fast`, `--fp-contract=allow` and individual rounding, subnormal, NaN and exception defaults. These are interface sketches. Source overrides follow [lexical precedence](../language/attributes.md#inheritance-and-precedence). Optimization level alone cannot alter an explicit guarantee.

Consider changing a file's `contract_fma` from `allow` to `off`.

| Dependency | Required work |
| --- | --- |
| Function that inherited `allow` | Recompute affected operations and dependent code |
| Function already specifying `off` | Its effective field is unchanged. Reuse code if all other dependencies still match. |
| Function in another file with no dependency | No semantic invalidation from this edit alone |
| Caller that inlined a changed body | Revalidate the inlined copy even with an unchanged signature |
| Cached constant computed by a changed function | Reevaluate before reusing dependent values or selected branches |
| IDE view showing where an unchanged value came from | Refresh any stale provenance independently of code reuse |

Include target features, actual inputs, selected overloads and relevant compiler options in the dependency model. A compilation unit or link step may still need rebuilding. The existing ASIL experiment models view invalidation only. Function-level reuse and contract-table compression remain implementation proposals.

### Inactive edits and configuration changes

In the [`submit_impl` example](../language/compile-time-evaluation.md#file-scope-and-forward-calls), consider a device build with `USE_DEVICE_QUEUE` true. Distinguish the syntax snapshot visible to the editor from the active semantic inputs.

| Edit | Expected work |
| --- | --- |
| Edit only a syntactically valid host body | Recheck affected syntax and refresh source maps. With identical active facts and dependencies, reuse type and ownership checks, proofs, optimized AIR and target code. |
| Leave a delimiter unclosed in that host body | Report a syntax error even for the device build. |
| Change the flag or a target fact used by a reached test | Repeat selection. Rebuild affected imports, overload sets, contracts, captures and dependencies, including those of earlier callers. |
| Edit an active body without changing its signature | Recheck that body and dependents that used it for evaluation, proof or inlining. Signature-only users can retain their result if all other inputs match. |

Track the reached tests and their dependencies even when no arm is enabled. An inactive body supplies no semantic dependencies for that build. Other configurations may depend on it. Include target identity, actual semantic inputs and compiler policy in reuse decisions. Keep diagnostics and debug locations current even when machine code is reused.
