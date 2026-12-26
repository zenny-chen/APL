# Calling conventions and ABI lowering

[ASC overview](../../README.md#asc-compiler) · [Function types](../language/functions.md) · [Overloading](../language/overloading.md) · [Diagnostics](diagnostics.md)

**Design direction.** AL defines one native call model. ASC chooses how to realize each call on a target. Ordinary AL source uses `fn` on every platform. Physical conventions such as `__stdcall` never distinguish AL types, signatures or overloads.

A calling convention specifies how an entry receives arguments, returns results and preserves machine state. A binary interface also needs compatible data layouts, alignment, symbol names and any applicable unwinding rules. ASC must honor the complete interface wherever independently generated code meets.

## Array arguments

[Passing modes](../language/functions.md#parameter-modes) belong to AL and ASIL. The target ABI may split a value across registers, pass a hidden address, construct in caller-provided storage or inline the entire operation. For `Array<T, N>` by value, retain the exact type and independent value semantics, any ownership transfer and a single cleanup obligation. A hidden address cannot expose a caller alias, extend a temporary or let a callee mutate an independent source. Storage reuse after a move still requires valid lifetimes.

A `ref` or `ref mut` call preserves the required loan and observable identity. Materialize a stable address when observable. A backend choosing the same physical arguments for all three modes must still distinguish their overloads, permit the right writes and honor [escape contracts](../language/escape.md). Array-to-pointer conversion is never implicit.

## From a call to an entry point

```text
type BinaryOp = fn(i32, i32) -> i32

fn add(a: i32, b: i32) -> i32 {
    return a + b
}

pub fn get_operator() -> BinaryOp {
    return add
}
```

Assume a separately compiled client can call `get_operator`. It can invoke `add` without ever naming that private function. The returned entry must obey the convention that clients use to call a `BinaryOp` for this target profile. Internal linkage alone cannot establish that the compiler controls every call.

| Layer | Responsibility |
| --- | --- |
| AL | Express the logical parameters, result and call semantics. |
| ASIL | Publish the full signature, identity and contract. Reference foreign binding metadata when needed. |
| AIR-H | Preserve the selected function ID or the type of an indirect call, plus effects and control flow. |
| AIR-M | Analyze actual targets, address uses and escape. Consider inlining and specialization. |
| AIR-L | Choose compatible physical entries and call sites, lower arguments and results, and insert adapters. |
| Backend | Allocate registers, build stack frames, preserve machine state and emit target symbols. |

An external binding constrains the compiler as soon as it is known. Physical register assignment can wait until the backend. Source visibility, object linkage, export policy and address escape answer separate questions.

## Which calls may change convention?

**Invariant.** Every possible runtime target of a call must accept the physical interface emitted at that site. For an indirect call this includes targets introduced by separately compiled code. A private convention is safe only when ASC controls or adapts every path to that entry.

| Situation | Permitted strategy |
| --- | --- |
| Only known direct calls | Inline or rewrite the callee and callers together. |
| Address taken, all possible callers and targets known | Choose one compatible convention for the call set or insert adapters. |
| Reference returned, stored externally or passed to an unknown caller | Expose a stable callable entry. Keep a private implementation if useful. |
| Separate compilation without a shared optimization pass | Use the agreed native ABI profile for calls crossing the boundary. |
| Whole-program or link-time optimization | Rewrite proven closed call paths. Retain entries needed by external clients or dynamic replacement. |
| Foreign import, export or OS callback | Match the declared external interface exactly, including callback parameters. |

For the example above, ASC can keep one stable entry for all calls. Alternatively it can create an **ABI thunk**, a small wrapper that receives the public arguments and invokes a private implementation. Known calls may bypass the wrapper when binding rules allow. Unknown clients receive the stable entry. If AL later exposes function reference equality, the transformation must preserve the specified identity semantics.

The optimizer should compare register moves, spills, wrapper costs and code size before introducing a second entry. Internal calls can also use a target-specific register assignment if the compiler accounts for clobbers, stack alignment, unwind requirements and every affected caller.

## Target profiles and foreign bindings

**Proposal.** Objects built separately should agree on a target, a native ABI version and all layout options that affect the boundary. Record those facts in build metadata and reject incompatible combinations unless a verified adapter exists. A source-level `pub` alone does not promise a stable DLL export.

One possible configuration for **32-bit Windows on x86** follows. These keys illustrate a design for ASC.

```toml
[target]
triple = "i686-pc-windows-msvc"

[abi]
native_version = 1
native_public = "stdcall"
native_private = "auto"
foreign = "explicit"
c_variadic = "cdecl"
```

Here `stdcall` is a project choice for Astra-controlled, fixed-arity public entries. A third-party library or OS callback fixes its own convention. Under the Microsoft x86 conventions, `__cdecl` uses caller stack cleanup and supports C variadic calls. With `__stdcall` the callee pops the stack arguments. With `__fastcall` the first two eligible arguments use ECX and EDX. These examples do not define x64 or ARM behavior.

A separate foreign binding description could associate an AL declaration with a library, link name, target convention, argument and result layouts, and callback conventions. ASC should report a missing or incompatible binding at that boundary. Where a foreign function value must enter native AL code, a compatible adapter can present the native callable interface. Passing a native callback out requires the reverse adaptation. A [capturing closure](../language/closures.md#environment-and-lowering) additionally needs a valid way to carry its environment for the callback's lifetime.

## A reproducible x86 example

This standalone LLVM IR example models the two entries for `add`. The public symbol follows `__stdcall`. The private function uses the x86 fastcall convention with two register arguments. LLVM's generic `fastcc` is a separate convention. The example keeps the private call visible for inspection.

```llvm
target triple = "i686-pc-windows-msvc"

define internal x86_fastcallcc i32 @add_impl(i32 inreg %a, i32 inreg %b) noinline {
  %sum = add i32 %a, %b
  ret i32 %sum
}

define x86_stdcallcc i32 @add_public(i32 %a, i32 %b) {
  %r = call x86_fastcallcc i32 @add_impl(i32 inreg %a, i32 inreg %b)
  ret i32 %r
}
```

Save the block as `abi.ll` and use an LLVM installation with the x86 target.

```sh
llc -O2 -filetype=asm abi.ll -o -
```

The relevant instructions below were observed with LLVM 17 and 19 using the target machine API. Labels and instruction choices may vary by backend version.

```asm
_add_public@8:
    movl 4(%esp), %ecx
    movl 8(%esp), %edx
    calll @add_impl@8
    retl $8

@add_impl@8:
    leal (%ecx,%edx), %eax
    retl
```

At the public entry, the return address occupies the first stack word. The wrapper loads the next two words into registers. The private callee returns their sum in EAX. The wrapper then removes eight argument bytes on return. This tests argument placement and cleanup in generated assembly. It does not exercise a Windows loader, a DLL export table or an AL compiler.

## Preserving source semantics

- **Overloads and symbols.** `run()` and `run(unit)` have different logical keys even if neither receives any physical data. Preserve distinct identities through lowering. If both are exported, provide distinguishable symbols or diagnose a conflicting foreign name.
- **Results and effects.** A [`unit` result](../language/unit-and-never.md#representation-and-effects) can need no storage. Preserve observable writes and synchronization. A `never` call has no normal successor. An adapter cannot synthesize a normal return from it.
- **GPU calls.** A backend may place a proven subgroup-uniform material ID in a scalar register and varying positions in per-lane registers. It must preserve the required execution mask, address spaces and participation constraints. When a target cannot support an indirect call, prove an equivalent lowering or issue a diagnostic.
- **Separate builds.** Vary optimization levels independently for producer and consumer. An escaped `BinaryOp` must retain its agreed entry ABI. A mismatched ABI version should fail validation before the call can execute.

## Platform references

- Microsoft Learn on x86 [`__cdecl`](https://learn.microsoft.com/en-us/cpp/cpp/cdecl?view=msvc-170), [`__stdcall`](https://learn.microsoft.com/en-us/cpp/cpp/stdcall?view=msvc-170) and [`__fastcall`](https://learn.microsoft.com/en-us/cpp/cpp/fastcall?view=msvc-170)
- LLVM [calling conventions](https://llvm.org/docs/LangRef.html#calling-conventions) and [llc command guide](https://llvm.org/docs/CommandGuide/llc.html)
