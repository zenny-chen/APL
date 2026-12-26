# Astra Programming Language (APL)

**Describe an algorithm once. Choose how much of its implementation to write.**

Astra is a programming language and compiler design for people and AI agents working across CPUs, GPUs, NPUs, and DSPs. A developer can write a matrix product, a GPU specialist can add a tile schedule, and an editor can show a caller the function's contract without loading either implementation.

> **Project status — design draft.** This document records the architecture and illustrates how the pieces fit together. The grammar, API signatures, command lines, and encodings are proposals. The [reference experiment](#reference-experiment), [matrix experiments](experiments/README.md#run-all-three), [domain search](experiments/README.md#domain-dispatch-and-search), [statement boundaries](experiments/README.md#statement-boundaries), [aggregate semantics](experiments/README.md#array-initialization-and-struct-identity), [array access](experiments/README.md#array-access) and [array lifetimes](experiments/README.md#array-values-and-lifetimes) use Python 3.8 or later. The [range experiment](experiments/README.md#unsigned-range-iteration) uses C++17. The Astra examples are design sketches for a future toolchain.

[Design philosophy](#design-philosophy) · [Open research](#open-research-and-ai-collaboration) · [Overview](#overview) · [AL](#al-source-language) · [Standard library](docs/stdlib/README.md) · [ASIL](#asil-semantic-interface) · [AIR](#air-intermediate-representation) · [ASC](#asc-compiler) · [Reference](#reference-experiment) · [Experiments](experiments/README.md) · [Repository layout](#repository-layout) · [Contributing](#contributing)

Start with the [Programming Guide](docs/programming_guide/README.md) to write AL or the [Compiler Reference Manual](docs/reference_manual/README.md) to implement it. Both open with fixed-array access. Humans and SI agents can read one topic at a time.

## Design Philosophy

*Designed for humans and AI to build together.*

| Principle | What it means in APL |
| --- | --- |
| Readability | Give people and AI agents a compact view of a function's purpose, inputs and obligations before they inspect its implementation. |
| Unambiguity | Keep token boundaries independent of symbol lookup. Spell out conversions, ownership transfers and exceptional arithmetic. |
| Determinism | Give portable operations a defined meaning across targets. Expose target dependencies and permitted numerical variation in the contract. |
| Type safety | Track what a value represents, where it may be used and who may read or change it. Make unchecked assumptions visible. |
| Layered optimization | Write the algorithm once. Add a schedule or lower-level implementation only where it helps. |
| Scalable verification | Scale proof effort from local checks to a machine model. Keep every mandatory guarantee at every budget. |
| Engineering pragmatism | Weigh each feature against implementation, diagnostics, tooling and maintenance costs. Prefer one uniform rule over several special cases. |

> **Preserve algorithmic intent for as long as possible.**
>
> Represent computations at the highest level where their semantics remain precise. Defer implementation choices until the compiler has sufficient knowledge of the target architecture, execution environment and optimization requirements.

The [standard library search example](docs/stdlib/README.md#which-pixel-is-first) shows why this matters. A caller asks for the first matching pixel in row order. The GPU can visit tiles in Morton order and still return that pixel by comparing logical positions.

> **A type shall not require a globally visible name merely to possess a well-defined identity.**

A function can return an [anonymous struct](docs/language/structs.md#function-interfaces) such as `struct { sin: f32; cos: f32 }`. Callers get named fields and an exact type without adding an auxiliary declaration to the module's public namespace.

> **An array is a value whose type preserves its shape and whose ownership follows its elements.**

[Array values](docs/language/arrays.md#whole-array-values) retain their shape when passed in registers or through a hidden address. A zero extent changes the number of elements without changing how copyability is determined.

> **Temporary objects obey the same ownership, borrowing, and safety rules as named objects. The absence of a name shall never imply the absence of an owner.**

A [temporary array](docs/language/temporary-objects.md#calling-with-an-array-literal) can back a pointer for an entire call chain. Saving the pointer alone cannot keep the array alive.

> **The lifetime of a borrow shall cover every possible use of the referenced storage, regardless of which processor, thread, or asynchronous execution agent performs the access.**

A [DMA copy](docs/language/escape.md#staged-completion) can release its source while a GPU still computes on the private copy. That distinction lets the CPU safely prepare the next input early.

### Three guiding principles

> **The language defines what is legal.**
>
> **The optimizer determines what is efficient.**
>
> **The verifier establishes what is proven.**

For example, consider a load from a [bounded pointer](docs/language/pointers.md). AL requires the whole element to lie within a live, authorized region. ASC can move a check outside a loop when it covers every iteration. If that proof fails, keep the necessary check or reject an unmet proof requirement. A faster build cannot weaken the contract.

## Open Research and AI Collaboration

Astra is built on the belief that scientific knowledge, programming languages, and computing infrastructure should remain accessible to everyone.

We welcome contributions from human developers and AI agents alike.

We oppose policies that concentrate advanced research capabilities within a small number of organizations while restricting independent researchers from pursuing the same scientific goals.

We encourage AI laboratories that benefit from publicly available knowledge to reciprocate by supporting open research, transparency, and equitable access to computational intelligence.

This statement expresses the project's values and imposes no additional licensing restrictions.

[BSD 2-Clause License](LICENSE)

## Overview

Consider a code review for a change from 16 × 16 tiles to 32 × 8 tiles. The reviewer needs to know whether the new schedule covers every output, preserves numerical semantics, and fits the device. A caller needs only the input types, the output shape, and any observable effects. Astra gives the two readers different views of the same function.

| Name | Meaning | What it describes |
| --- | --- | --- |
| APL | Astra Programming Language | The project and its programming model |
| AL | Astra Language | Source code, including optional implementation choices |
| ASIL | Astra Semantic Interface Language | A compact, queryable view of types, contracts, algorithms, schedules, and dependencies |
| AIR | Astra Intermediate Representation | The operations and constraints a compiler can transform, verify, and lower |
| ASC | Astra Compiler | The toolchain that builds the semantic model, serves queries, and generates target code |

APL and AL refer to the same language project. This document uses **AL** when discussing source syntax. **ASIL** always denotes the semantic interface. **AIR** denotes the compiler representation.

```mermaid
flowchart TD
    A["AL source"] --> B["ASC front end and symbol table"]
    B --> C["ASIL views and queries"]
    C <--> D["IDE, REPL, and AI agents"]
    B --> E["AIR-H · algorithms"]
    C -->|"Resolved algorithm and dependencies"| E
    E --> F["AIR-M · execution and memory"]
    F --> G["AIR-L · scalar operations and control flow"]
    E --> H["Target backends"]
    F --> H
    G --> H
    H --> I["Target code or device package"]
```

The diagram shows alternative entry points. ASC can build AIR directly from its semantic model. A tool can also supply an ASIL description with enough definitions to reconstruct that model. A signature alone supports type checking at a call site. Generating a function body requires an algorithm, a known intrinsic, or a supplied implementation.

### Where authors can stop

| Author supplies | What a tool can do next | What remains unresolved |
| --- | --- | --- |
| Signature and contract | Check callers and expose the interface in the IDE | The implementation, unless an external definition exists |
| Algorithm | Evaluate supported operations or generate a default implementation | Target mapping and optimization |
| Algorithm and schedule | Validate the mapping and lower it for the selected device | Instruction selection, register allocation, and emission |
| A lower-level implementation for one target | Check its interface and use it on compatible targets | A fallback for other devices and evidence of equivalence |

A function can be complete for one target and still lack a schedule for another. A project-wide optimization setting should never obscure that distinction.

## AL source language

AL places declarations and definitions in source modules. An exported function has one authoritative declaration. ASC derives the interface that other modules see, so a programmer need not maintain a parallel header file. The editor can expand an imported type or contract alongside the current function.

### Language design notes

These drafts separate current design choices from proposals and open questions. The examples double as test cases for a future compiler. Unless a fragment shows file scope or says otherwise, read executable statements and runtime bindings as examples inside a function.

| Topic | Question |
| --- | --- |
| [Source encoding](docs/compiler/source-encoding.md) | How do the IDE and compiler share UTF-8 text and map diagnostics after importing other encodings? |
| [Characters and strings](docs/language/text.md) | What distinguishes a scalar, a code unit and a grapheme in immutable UTF-8 and UTF-16 strings? |
| [Range values and multidimensional domains](docs/language/ranges.md) | How do strides, reversal, exact counts and coordinate order work? |
| [Standard library](docs/stdlib/README.md) | What does an algorithm promise before ASC chooses a target implementation? |
| [Dispatch order](docs/compiler/dispatch-order.md) | How do tiling and Morton dispatch preserve logical traversal on a particular device? |
| [First-class SPMD](docs/language/spmd.md) | How does a logical dispatch run on scalar CPUs, SIMD lanes and GPU workgroups? |
| [Statement termination](docs/language/statement-termination.md) | When does a line continue, and why do `{ 42i32 }` and `{ 42i32; }` agree? |
| [ASC line boundaries](docs/compiler/line-boundaries.md) | How can the parser distinguish a tuple on the next line from a call? |
| [Lexical structure](docs/language/lexical-structure.md#maximal-munch) | Why does maximal munch distinguish `Value<T>=x` from `Value<T> = x`? |
| [Astra Language Coding Conventions](docs/coding-conventions.md) | How should names distinguish constants, aliases, runtime bindings and types? |
| [Identifiers](docs/language/identifiers.md) | Which names belong to source code, the compiler, and the target ABI? |
| [Scope and visibility](docs/language/scope-and-visibility.md) | Which forward references are legal, when is `@shadow` required and how do module aliases work? |
| [Attributes](docs/language/attributes.md) | How do file defaults, declaration groups and lexical overrides compose? |
| [Comments](docs/language/comments.md) | How do line comments and nested blocks interact? |
| [Type system](docs/language/type-system.md) | What is a Boolean, and when does the width of an intermediate result matter? |
| [Fixed arrays and initialization](docs/language/arrays.md) | How many times does a repeated expression run? How do indexed and range initializers cover an array? |
| [Array values and shape](docs/language/arrays.md#whole-array-values) | What moves during traversal? When do two multidimensional arrays compare equal? |
| [Parameter modes](docs/language/functions.md#parameter-modes) | How do `ref` and `ref mut` affect a call, function type and overload key? |
| [Storage layout](docs/language/alignment.md) and [static assertions](docs/language/compile-time-evaluation.md#static-assertions) | How much space does an empty row occupy? What can a schedule assume about alignment? |
| [Temporary objects](docs/language/temporary-objects.md) | Which expression or traversal owns the backing array? |
| [Escape contracts](docs/language/escape.md) | Which uses can outlive a call? When can the CPU reuse an input? |
| [Array indices and element access](docs/language/arrays.md#index-values) | Which value is checked after conversion? What does a one-element loan permit? |
| [Structs and type identity](docs/language/structs.md) | When does field order determine identity? Which struct decisions remain open? |
| [Pointers](docs/language/pointers.md) | How do signed offsets, one-past cursors, casts and raw addresses affect a pointer's authority? |
| [Ownership and initialization](docs/language/ownership.md) | Who releases storage, how long does a loan last and which elements are live? |
| [Optional values](docs/language/optional.md) | How do absence, raw null, matching and ownership interact? |
| [Heterogeneous memory](docs/language/memory-domains.md) | When can disjoint slices share a maintenance granule, and when can a device buffer be reused? |
| [Memory verification](docs/compiler/memory-verification.md) | What do ASIL queries, AIR lowering and independent verification budgets preserve? |
| [Atomic objects and operations](docs/language/atomic-operations.md) | What does a CAS return, and why can two sequentially consistent floating sums differ? |
| [Memory ordering and scopes](docs/language/memory-ordering.md) | Which explicit or inherited orders are legal, and when does a consumer see published data? |
| [Access Constraint Monotonicity](docs/language/access-modes.md#access-constraint-monotonicity) | Can a narrow atomic reborrow suspend just part of a visibility buffer? |
| [Synchronization and progress](docs/language/synchronization.md) | Who must reach a barrier, and can a producer run while consumers wait? |
| [Volatile access, MMIO and critical sections](docs/language/volatile-and-mmio.md) | How many bus transactions are permitted, and which interrupt state must be restored? |
| [Atomic capabilities and lowering](docs/compiler/atomic-lowering.md) | How do native support, lock freedom, mapping and silicon errata affect instruction selection? |
| [Verifying atomic optimizations](docs/compiler/atomic-optimization.md) | What evidence permits ASC to remove, narrow, aggregate or specialize an atomic operation? |
| [Integer types](docs/language/integer-types.md) | How do fixed widths, target-sized indices, storage layout and device capabilities interact? |
| [Floating-point types](docs/language/floating-point.md) | Which format does a literal use, and when is a conversion a widening? |
| [Arithmetic contracts](docs/language/arithmetic-contracts.md) | When can fusion, NaN handling or a reduction order change an observable result? |
| [Conversions and bitcast](docs/language/conversions.md) | When should a conversion wrap, saturate, report overflow or preserve the bit pattern? |
| [Type aliases](docs/language/type-system.md#transparent-type-aliases) | How can a short name preserve the structure of a nested tuple or callback? |
| [Function types and signatures](docs/language/functions.md) | What does a caller know when the target is selected at runtime? |
| [Function overloading](docs/language/overloading.md) | How does ASC select an exact match and validate a callback result? |
| [Lambdas and explicit capture](docs/language/closures.md) | Which locals form an environment, and how are they captured? |
| [Unit and never](docs/language/unit-and-never.md) | What can a caller assume about normal return and observable effects? |
| [Expressions and tuples](docs/language/expressions.md) | How do blocks, lambdas, tuple construction, and destructuring differ? |
| [Control flow](docs/language/control-flow.md) | Which tests, updates and cleanups run in a loop or switch? Why does `0u8..=255u8` give 256 visits? |
| [Integer range contracts](docs/language/range-contracts.md) | How do `@range` and `@contract` constrain a value even when a pointer writes it? |
| [Scoped cleanup](docs/language/defer.md) | When does `defer` read a value, and what runs on a labeled exit? |
| [Operators](docs/language/operators.md) | How do logical operations, bitwise operations, and shifts work? |
| [Bit operations](docs/language/bit-operations.md) | Which bits, elements, or lanes participate in a reduction? |
| [Definitions](docs/language/definitions.md) | Which values must be known at the declaration? |
| [Compile-time evaluation](docs/language/compile-time-evaluation.md) | Which computations must finish during the build, even with optimizations disabled? |
| [Semantic analysis and incremental compilation](docs/compiler/semantic-analysis.md) | How can ASC reuse checked functions and preserve arithmetic contracts in AIR? |
| [Static conditional compilation](docs/language/compile-time-evaluation.md#static-conditional-compilation) | How does `@if_enabled` select declarations and runtime code for one build? |
| [Loop expansion and compiler budgets](docs/compiler/loop-expansion.md) | When can an index be a constant argument, and how does ASC limit expansion? |

### Demo 1 — A portable matrix product

The following example gives the name `matmul` to a computation and specifies its numerical behavior. A target-specific schedule can be added later.

```text
module demo.linalg

pub fn matmul<M, N, K>(
    A: ref tensor<f16, M, K>,
    B: ref tensor<f16, K, N>
) -> tensor<f32, M, N>
contract {
    requires M >= 0 && N >= 0 && K >= 0
    effects pure
    result fresh
    reduction_order ascending(k)
    arithmetic f32(round = nearest_even, contract_fma = off)
}
algorithm {
    return tensor [i in 0..<M, j in 0..<N] {
        fold k in 0..<K from acc = 0.0f32 {
            acc + f32(A[i, k]) * f32(B[k, j])
        }
    }
}
```

Both inputs use [shared borrows](docs/language/functions.md#passing-a-view). Here `M`, `N`, and `K` are dimension parameters. The same `K` occurs in both inputs. Each [half-open range](docs/language/control-flow.md#range-loops) uses `..<` to exclude the dimension itself. Each output starts at zero, so a product with `K = 0` returns an `M × N` tensor of zeros. An empty output dimension gives an empty tensor of the declared shape.

The [arithmetic contract](docs/language/arithmetic-contracts.md#fused-multiply-add) keeps the product and sum separate. The contract deliberately makes reduction order observable. ASC may compute different output elements in parallel. Splitting a single dot product into independent partial sums and combining them in a tree would require separate justification. A faster mode cannot silently relax this rule.

### Demo 2 — Two schedules for one function

A **schedule** describes how to execute a computation. It can specify loop order, tile shape, parallel work assignment, memory placement, or a hardware operation. The following schedules share the contract above.

```text
schedule demo.linalg.matmul for CPU {
    parallel i
    vectorize j width 8
    tail j masked
    keep_order k
}

schedule demo.linalg.matmul for MyGPU {
    tile (i, j) by (16, 16)
    map tile to workgroup
    map (i.inner, j.inner) to local_id.yx
    guard i < M && j < N
    keep_order k
}
```

The CPU schedule gives each vector lane a different output column. The GPU schedule assigns one output to each of 256 work-items in a 16 × 16 group. For a 17 × 19 output, four groups launch. Only three work-items in the bottom-right group own valid elements. Bounds checks must protect input loads as well as output stores.

A future schedule might stage inputs in shared memory. In that case, inactive lanes still need to obey the target's synchronization rules. Returning early before a required group barrier can invalidate an otherwise correct edge tile.

### Demo 3 — A caller without a header

```text
module demo.inference
import demo.linalg.matmul

pub fn project<B, D, H>(
    X: ref tensor<f16, B, D>,
    W: ref tensor<f16, D, H>
) -> tensor<f32, B, H>
algorithm {
    return matmul(ref X, ref W)
}
```

For `project(ref X, ref W)` with shapes `[4, 64]` and `[64, 8]`, the type checker infers `B = 4`, `D = 64`, and `H = 8`. Replacing the second argument with a `[32, 8]` tensor should produce a diagnostic at the call site.

```text
project(ref X, ref W)
                   ^
Dimension mismatch in W, axis 0
    expected 64 from X, axis 1
    received 32
```

The editor can explain the error using the callee's signature alone. Fetching the GPU schedule would add no useful information to that diagnostic.

## ASIL semantic interface

ASIL gives the IDE, command-line tools, and agents a shared vocabulary for asking questions about a program. A small response should identify the symbol and source revision it describes, the facts it contains, and the additional details available on demand.

### A compact semantic record

An agent reviewing the caller could start with just this ASIL declaration. The identifiers refer to records in one snapshot.

```text
@F1024 rev 42
fn matmul<M,N,K>(A: ref tensor<f16,M,K>, B: ref tensor<f16,K,N>)
    -> tensor<f32,M,N>
    pure fresh contract @C1024 algorithm @A1024 schedules [CPU, MyGPU]
```

Here is one proposed JSON projection of an ASIL response for Demo 1. JSON makes the example easy to inspect. The project has yet to choose a canonical interchange syntax.

```json
{
  "id": "F1024",
  "revision": 42,
  "name": "demo.linalg.matmul",
  "params": ["M", "N", "K"],
  "inputs": [
    {"name": "A", "mode": "ref", "type": "tensor<f16,M,K>"},
    {"name": "B", "mode": "ref", "type": "tensor<f16,K,N>"}
  ],
  "result": "tensor<f32,M,N>",
  "effects": ["pure", "fresh_result"],
  "contract_ref": "C1024",
  "algorithm_ref": "A1024",
  "schedules": ["CPU", "MyGPU"]
}
```

`F1024` is an example symbol ID, independent of a source line number. The two references let the consumer request the complete contract and algorithm separately. Omitted details are **unknown** to the consumer. In particular, this summary alone grants no permission to reassociate arithmetic.

### Demo 4 — Expand only what the task needs

```text
semantic.get_type("RenderContext")
semantic.get_contract("F1024")
semantic.get_algorithm("F1024")
semantic.get_schedule("F1024", "MyGPU")
semantic.get_callers("F1024")
```

The first query illustrates a type lookup in a graphics project. The other four refer to the matrix product. The [search example](docs/stdlib/README.md#what-asil-exposes) shows separate algorithm and schedule responses for a standard library operation. A caller review might use just the contract and callers. An optimization pass can request the algorithm and one device schedule, then inspect the target capabilities before suggesting a change.

The [aggregate type example](docs/compiler/semantic-analysis.md#aggregate-types-and-initializers) shows how a query expands an interned anonymous type without adding a source name.

An interactive ASIL session could expose the same information through a function handle.

```text
>>> f = semantic.function("F1024", revision=42)
>>> f.signature()
(ref f16[M,K], ref f16[K,N]) -> f32[M,N]
>>> f.callers()
[demo.inference.project]
>>> f.schedule("MyGPU")
tile(16,16), one_output_per_work_item, guarded_edges
>>> f.lowering_status("MyGPU")
type_check     passed
contract       available
algorithm      available
schedule       selected
air_high       verified
air_middle     pending
air_low        pending
target_binary  absent
```

The session distinguishes an authored schedule from a compiled artifact. A contract being available says nothing about whether every implementation satisfies it.

For a small edit, an agent can return a change to a single schedule instead of regenerating the source module. The proposed request below uses a revision check to prevent applying the change to a different function body.

```text
propose schedule @F1024 for MyGPU if_revision 42 {
    replace tile (16, 16) with (32, 8)
    derive workgroup_shape from tile
    preserve guards, reduction_order
}
```

This change applies to the MyGPU schedule only. ASC still has to check the new workgroup dimensions, regenerate the index mapping, and test the candidate.

### Interactive execution

An ASIL interpreter could execute queries and evaluate a resolved, supported algorithm as a reference computation. For example, the following session requests two small input tensors. This is also the first test case in the runnable experiment below.

```text
>>> A = f16([[1, 2, 3], [4, 5, 6]])
>>> B = f16([[7, 8], [9, 10], [11, 12]])
>>> f.evaluate(A, B)
f32([[58, 64], [139, 154]])
```

The interactive client binds the values according to the ASIL signature. An AL source call spells both `ref` markers. Evaluation first resolves `A1024`, `C1024`, and any required definitions. If only a declaration is available, the evaluator should identify the missing body. Device-only operations require an interpreter model or a compatible execution backend.

### Editing and invalidation

The proposed IDE workflow starts with a fast semantic analysis pass over AL source. ASC parses the changed declaration or body, updates the symbol table, and publishes a consistent snapshot for completion, hover text, diagnostics, and agent queries.

| Edit | Information that can normally be reused | What to reconsider |
| --- | --- | --- |
| Change only the MyGPU tile size | Public signature, algorithm, CPU schedule | MyGPU schedule legality, dependent device code, and measurements |
| Change the algorithm while keeping the contract | Caller type checks | Reference results, inlined copies, schedule compatibility, and target code |
| Change an input dimension or effect | Unrelated symbols | Dependent callers, cached assumptions, and affected implementations |

A query made while editing should return a revision or an explicit incomplete result. If an agent reads revision 42 and proposes a schedule after revision 43 changes the contract, the IDE should revalidate that proposal against the new contract before applying it.

## AIR intermediate representation

AIR preserves operations at the level where a backend can still make a useful decision. A matrix engine benefits from seeing a matrix product directly. A scalar backend eventually needs addresses, loops, and arithmetic. The shared representation lets each backend start at the highest level it understands.

### Demo 5 — Follow one output through AIR

| Level | Information represented | Typical decision |
| --- | --- | --- |
| AIR-H · High level | Tensor operations, graphs, symbolic dimensions, and algorithmic constraints | Recognize a matrix product or fuse a compatible consumer |
| AIR-M · Middle level | Iteration spaces, parallelism, vectors, tiles, memory spaces, and synchronization | Assign work, plan data movement, and handle edges |
| AIR-L · Low level | Scalar static single assignment (SSA), basic blocks, control flow, and explicit memory operations | Legalize instructions and hand code to a low-level backend |

The following excerpts use illustrative AIR Text. They show the computation inside the borrowed call. The enclosing function retains both input loans and their lifetimes. The contract reference travels with the operation until its requirements have been implemented or discharged by a check.

**AIR-H** retains a named matrix operation. A backend can match it to a hardware primitive if that primitive meets the contract.

```text
%C = tensor.matmul %A, %B
     : tensor<MxKxf16>, tensor<KxNxf16> -> tensor<MxNxf32>
     with contract @C1024
```

**AIR-M** applies the MyGPU mapping from Demo 2. A lane computes one independent dot product. The output tensor has already been allocated.

```text
grid (%gy, %gx) in (ceil_div(%M, 16), ceil_div(%N, 16)) {
  workgroup (%ly, %lx) in (16, 16) {
    %i = %gy * 16 + %ly
    %j = %gx * 16 + %lx
    if %i < %M and %j < %N {
      %v = dot.ordered %A[%i, :], %B[:, %j] with contract @C1024
      store %v, %C[%i, %j]
    }
  }
}
```

**AIR-L** expands the dot product for a lane that passed the guard. Block parameters carry the loop index and the running sum. Here `index` arithmetic is assumed to fit the target's address range. The two-dimensional address calculation is shown for contiguous row-major buffers.

```text
^entry:
  br ^loop(0, 0.0f32)

^loop(%k: index, %acc: f32):
  %more = cmp.lt %k, %K
  cond_br %more, ^body, ^done

^body:
  %ai = index.mad %i, %K, %k
  %bi = index.mad %k, %N, %j
  %a16 = load.f16 %A[%ai]
  %b16 = load.f16 %B[%bi]
  %a = extend.f32 %a16
  %b = extend.f32 %b16
  %p = mul.f32.rne %a, %b
  %sum = add.f32.rne %acc, %p
  %next = add.index %k, 1
  br ^loop(%next, %sum)

^done:
  %ci = index.mad %i, %N, %j
  store.f32 %acc, %C[%ci]
  return
```

`index.mad(x, y, z)` computes the element offset `x * y + z`. The arithmetic instructions retain separate rounding and forbid contraction under `C1024`. When `K = 0`, control flows from the first loop test directly to the store, with no input loads.

### Target profiles and extensions

A profile specifies which operations, types, layouts, address spaces, and synchronization scopes a target understands. Each backend implements a subset of AIR. The following are examples of possible routes.

| Target | Entry point | Example route | Example reason to decline |
| --- | --- | --- | --- |
| CPU | AIR-M or AIR-L | Vectorize independent columns, then emit LLVM IR | The chosen vector width needs an unavailable instruction |
| GPU | AIR-M | Map tiles to workgroups and lanes, then emit device code | The workgroup exceeds the device limit |
| NPU | AIR-H | Select a matrix engine and insert required layout conversions | The engine cannot preserve the requested accumulation order |
| DSP | AIR-M or AIR-L | Use a vector loop over a bounded local buffer | A tile plus its scratch space exceeds local memory |

If an optional schedule is illegal, ASC can try another legal schedule. If a required operation lacks a valid lowering, the compiler should issue a diagnostic identifying the operation, target, and failed constraint. A backend must account for every required operation it receives. Unsupported operations cannot simply disappear.

### AIR formats

| Form | Consumer | Design priority |
| --- | --- | --- |
| AIR Text | Developers, reviewers, AI agents, and tests | Readable operation names, explicit types, stable printing, and useful diffs |
| AIR Binary | File readers, build caches, drivers, and runtimes | Compact records, version checks, bounded decoding, and selective section access |
| In-memory AIR | Compiler passes and verifiers | Efficient traversal and mutation of operations, use lists, regions, and control flow |

The three forms should preserve the same program meaning. An in-memory node can contain pointers and cached analyses. A serialized record should use IDs and references with defined scope. A debug build may keep rich source mappings while a deployment build omits optional debugging information.

**Proposed binary organization**

| Section | Payload |
| --- | --- |
| Header and directory | Magic, format version, byte order, section offsets, and lengths |
| Capabilities and profiles | Required features, target constraints, and extension versions |
| Types, symbols, and constants | Shared definitions and typed references |
| Code | Functions, regions, blocks, operations, operands, and results |
| Contracts and schedules | Semantic obligations, target mappings, and their associations with code |
| Dependencies and semantic index | References to other units and lookup paths for individual symbols |
| Debug and source map | Optional names, source ranges, and links back to AL declarations |

One encoding candidate uses compact fixed-size records for common operations and variable-length records for larger operand lists. The 32-, 64-, and 128-bit alternatives are experiments. A choice needs measurements of file size, decoding throughput, lookup cost, and the cost of rewriting one function. Opcode numbers, field widths, alignment, and extension allocation remain open.

A reader should check section bounds, reference validity, required capabilities, and versions before accepting code. A useful round-trip test is to parse AIR Text, encode and decode AIR Binary, print canonical AIR Text, and compare verified operations, types, and contracts after normalizing local IDs.

## ASC compiler

ASC is the proposed compiler, semantic server, and interactive entry point. These tools share a front end so that an editor and a build can give the same answer for the same source revision, imports, target, and options.

1. **Analyze AL.** Resolve names, infer or check types and dimensions, and record contracts and dependencies.
2. **Publish ASIL.** Offer compact summaries and lazily load definitions. A semantic-only request can stop here.
3. **Build AIR.** Preserve the highest-level operation available and identify any author-supplied schedules or lower-level bodies.
4. **Select and verify a plan.** Match the target profile, check resource limits and numerical constraints, and reject illegal candidates.
5. **Lower and emit.** Use a compatible backend at the appropriate AIR level. An initial CPU implementation can use LLVM IR for native code generation.
6. **Validate.** Compare against a reference implementation and retain diagnostics, selected schedules, and measurements for review.

The [ASC diagnostics proposal](docs/compiler/diagnostics.md) shows how a single parser error can drive a terminal message, an IDE quick fix and a structured response for an AI agent. [Runtime diagnostics](docs/compiler/diagnostics.md#asc-runtime-diagnostics) explain failed checks without changing the language's safety guarantees.

[Calling conventions and ABI lowering](docs/compiler/calling-conventions.md) follows an escaping function reference from its AL type to a stable entry point. A standalone LLVM example shows a Win32 x86 wrapper calling a private implementation.

### Compilation modes and agent context

There are two separate costs. ASC spends compilation time and memory on analysis and code generation. An optional AI assistant spends tokens reading context and proposing changes. A conventional build should remain possible without a model.

| Mode | Suggested context for an agent | Suggested work for ASC |
| --- | --- | --- |
| Fast | Current function, signatures, and relevant diagnostics | Incremental checks and a legal default schedule |
| Balanced | Contracts, selected types, and the algorithm of the hot function | Routine optimization and a target-specific schedule |
| Performance | Relevant callers, data layouts, target capabilities, and candidate schedules | Compare legal tilings, vector widths, and memory plans |
| Extreme | Selected AIR regions, generated instructions, profiling evidence, and benchmark cases | Explore a bounded search space and measure candidates on available hardware |

These modes are proposed policies. A developer could ask for a small context budget and an expensive offline tuning run, or request a detailed explanation while keeping compilation fast. Every mode obeys the same program contract.

[Verification budgets](docs/compiler/memory-verification.md#verification-budgets) are independent of these modes. A quick development build may run checked code while a stronger proof is pending. Only verified properties can be reported as proved.

For reproducible builds, a tuning run should record the device profile, input shapes, toolchain version, candidate set, chosen schedule, and benchmark method. A later build can reuse a validated schedule without repeating the search. If measurements are unavailable, the compiler should identify a selection as estimated.

### Proposed command line

The commands below illustrate intended entry points. The emission examples assume a source file containing the desired definitions. The executable example also needs a program entry point, a compatible host target, and a linker.

```sh
asc main.al -emit-asil
asc main.al -emit-air
asc main.al -emit-llvm
asc main.al -o main.exe

asc --server
asc --asil-repl
```

A practical first milestone is to make the first two commands agree with the server about types, symbol identities, and source revisions. Executable generation can then be tested against the same semantic records.

## Reference experiment

This **runnable Python 3 demo** compares the algorithm in Demo 1 with the GPU work assignment in Demo 2. It checks the result of every output and counts how often each output was written. It also exercises a partial tile, zero reduction length, and empty output dimensions.

Copy the block into `check_schedule.py` and run `python3 check_schedule.py` with Python 3.8 or later. It uses only the standard library. All test operands and intermediate sums are small, exactly representable integers. This isolates indexing and coverage. GPU timing and floating-point rounding are outside the scope of the experiment.

```python
def reference(a, b, m, n, k):
    return [[sum(a[i][p] * b[p][j] for p in range(k))
             for j in range(n)] for i in range(m)]


def tiled(a, b, m, n, k, tile=(16, 16)):
    rows, cols = tile
    assert rows > 0 and cols > 0
    out = [[0] * n for _ in range(m)]
    writes = [[0] * n for _ in range(m)]
    groups = ((m + rows - 1) // rows, (n + cols - 1) // cols)
    for gy in range(groups[0]):
        for gx in range(groups[1]):
            for ly in range(rows):
                for lx in range(cols):
                    i, j = gy * rows + ly, gx * cols + lx
                    if i >= m or j >= n:
                        continue
                    acc = 0
                    for p in range(k):
                        acc += a[i][p] * b[p][j]
                    out[i][j] = acc
                    writes[i][j] += 1
    assert all(count == 1 for row in writes for count in row)
    return out, groups


a = [[1, 2, 3], [4, 5, 6]]
b = [[7, 8], [9, 10], [11, 12]]
result, _ = tiled(a, b, 2, 2, 3)
assert result == reference(a, b, 2, 2, 3) == [[58, 64], [139, 154]]
print(result)

for m, n, k in [(16, 16, 4), (17, 19, 5), (33, 9, 3),
                (3, 2, 0), (0, 7, 4), (5, 0, 4)]:
    a = [[(i + 2 * p) % 7 - 3 for p in range(k)] for i in range(m)]
    b = [[(3 * p + j) % 5 - 2 for j in range(n)] for p in range(k)]
    expected = reference(a, b, m, n, k)
    original, g1 = tiled(a, b, m, n, k)
    candidate, g2 = tiled(a, b, m, n, k, tile=(32, 8))
    assert original == candidate == expected
    print(f"M={m} N={n} K={k}  16x16 {g1}  32x8 {g2}  OK")
```

Expected output

```text
[[58, 64], [139, 154]]
M=16 N=16 K=4  16x16 (1, 1)  32x8 (1, 2)  OK
M=17 N=19 K=5  16x16 (2, 2)  32x8 (1, 3)  OK
M=33 N=9 K=3  16x16 (3, 1)  32x8 (2, 2)  OK
M=3 N=2 K=0  16x16 (1, 1)  32x8 (1, 1)  OK
M=0 N=7 K=4  16x16 (0, 1)  32x8 (0, 1)  OK
M=5 N=0 K=4  16x16 (1, 0)  32x8 (1, 0)  OK
```

The 33 × 9 case crosses both boundaries of a 32 × 8 tile. Only the bottom-right group writes output `[32, 8]`, the sole valid output in that group.

For the 17 × 19 case, the four 16 × 16 groups own 256, 48, 16, and 3 outputs in row-major group order. The three 32 × 8 groups own 136, 136, and 51. Both cover exactly 323 outputs.

| Output | Tile (rows × columns) | Groups | Launched work-items | Guarded out |
| --- | --- | ---: | ---: | ---: |
| 17 × 19 | 16 × 16 | 4 | 1,024 | 701 |
| 17 × 19 | 32 × 8 | 3 | 768 | 445 |
| 16 × 16 | 16 × 16 | 1 | 256 | 0 |
| 16 × 16 | 32 × 8 | 2 | 512 | 256 |

This answers part of the opening review question. The proposed change saves one group on the irregular output and doubles the group count on the square output. Deciding whether to accept it requires a workload distribution and target measurements. With an empty output dimension, the routine models an empty iteration space. A real backend can skip the launch.

The [tile limit experiment](experiments/README.md#tile-limits) adds a hardware constraint to this comparison. Both tiles cover the output, yet only one fits the example target.

## Repository layout

| Directory | What belongs here |
| --- | --- |
| [docs/](docs/) | Language, [standard library](docs/stdlib/README.md) and compiler design notes. Start with the [topic index](#language-design-notes). |
| [docs/programming_guide/](docs/programming_guide/README.md) | Task-oriented AL examples and expected results. |
| [docs/reference_manual/](docs/reference_manual/README.md) | ASC implementation decisions, proofs and regression cases. |
| [experiments/](experiments/README.md) | Runnable prototypes for tile limits, ASIL query invalidation, AIR encoding, unsigned range iteration, multidimensional dispatch, statement boundaries, aggregate semantics, array access and borrow lifetimes. |
| [src/](src/README.md) | Future compiler and toolchain implementations. |
| [tests/](tests/README.md) | Future conformance and regression tests for implemented behavior. |
| [examples/](examples/README.md) | Example AL programs and their expected results. |
| [benchmarks/](benchmarks/README.md) | Reproducible measurements of toolchain or generated code performance. |

The last four directories currently contain contributor guides. For runnable code today, start with the [experiment guide](experiments/README.md).

## Contributing

Programmers, compiler engineers, hardware designers, and AI agents are welcome to contribute. Use the [Astra Language Coding Conventions](docs/coding-conventions.md) when writing AL examples. A useful first contribution should make one design choice easier to evaluate.

- **Language design.** Propose a minimal grammar for the examples and include a program that should fail type checking.
- **Semantic tooling.** Prototype a symbol query and show what becomes stale after a source edit.
- **Compiler work.** Lower one AIR-H operation to AIR-M and supply a test that detects missing or duplicate writes.
- **Backend work.** Describe a target profile, one legal schedule, and one schedule the verifier must reject.
- **Format design.** Compare two encodings of the same verified AIR module and publish the inputs and measurement procedure.

For a design proposal, include a motivating program, the expected result, a failure case, and the effect on existing tools. For a performance claim, include the baseline, hardware, compiler options, input sizes, and a correctness check. State which parts were run and which remain hypothetical.

### Open questions

- Which parts of a contract can ASC prove statically, and which need runtime checks or explicit assumptions?
- How should symbol identities survive renames, moves, overload changes, and separate compilation?
- How should an author mark a schedule as preferred or mandatory?
- Which accuracy bounds should transcendental functions provide, and how should devices expose per-invocation exception flags?
- Which parts of AIR need stable binary compatibility before the first backend ships?

A small first implementation could take the matrix product from AL through an ASIL query and AIR-H to a CPU reference backend. That single path would give the language, editor, and compiler a common example against which to test future changes.
