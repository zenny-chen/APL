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

1. Build the syntax tree and index declaration headers, body ranges and lexical parents. Preserve inactive syntax for diagnostics.
2. Resolve imports, ordered bindings and attribute descriptors as they become available. Evaluate reached static conditions. Only active declarations participate in the semantic view. Process earlier compile-time function bodies on demand when an initializer requires them.
3. Resolve active signatures, canonical types, contracts and exact overload keys. Reject duplicates across transparent declaration groups. Keep position-sensitive visibility for object references inside each body.
4. Check ordinary bodies against the resolved interfaces. Independent bodies can run in parallel. Track actual dependencies on constants, captures, contracts, specializations and targets.
5. Publish a consistent ASIL snapshot and lower checked operations to AIR. Later interprocedural passes can group mutually recursive functions by strongly connected component.

These stages can interleave. A later discovery cannot repair an earlier unavailable value. On a cycle in required evaluation, report the dependency path and the originating requirement. Ordinary mutual recursion alone is legal.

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
