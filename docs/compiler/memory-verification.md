# Pointer semantics and verification in ASC

[Design philosophy](../../README.md#design-philosophy) · [Semantic analysis](semantic-analysis.md) · [Pointers](../language/pointers.md) · [Ownership](../language/ownership.md) · [Memory domains](../language/memory-domains.md)

**Compiler proposal.** The language requires a valid access. ASC may prove the requirement or retain a permitted check. A required proof must be discharged before an artifact can claim that guarantee. The records, APIs, grades and command lines below illustrate a future toolchain.

## Semantic record

Model a pointer as (S, G, O, B, T, A, M, E, L). S identifies storage, G is an optional diagnostic generation, O is the byte position, B gives authorized allocation-relative byte bounds, T is the element type, A names the address space, M records permitted operations, E describes sharing or exclusivity, and L describes the loan lifetime. Keep initialization, mappings, outstanding device leases and coherence facts on their associated resources.

For an eight-element `i32` input occupying 32 bytes, consider `data.as_ptr().offset(2sz)`. Assume four-byte alignment and a shared read loan. A proposed ASIL response follows.

```json
{
  "revision": 43,
  "symbol": "P2048",
  "origin": "B2048",
  "generation": null,
  "offset_bytes": 8,
  "authorized_bytes": [0, 32],
  "relative_byte_bounds": [-8, 24],
  "relative_element_bounds": [-2, 6],
  "element": "i32",
  "address_space": "global",
  "access": "read",
  "sharing": "shared_access",
  "ownership": "borrowed",
  "lifetime": "L7",
  "alignment_bytes": 4,
  "alias_policy": "TargetA/Map3",
  "coherence_domain": "D1"
}
```

All intervals are half-open. At offset 32 the same loan has relative element bounds (−8, 0). The end cursor can move backward but cannot load. A constrained two-byte cast can keep the same origin and current position while losing the authority to load an `i32`. The revision and symbol IDs identify a snapshot. They are independent of any physical pointer address.

### ASIL queries

```text
semantic.get_pointer_info("P2048")
semantic.get_bounds("P2048")
semantic.get_lifetime("P2048")
semantic.get_escape_summary("F2048")
semantic.may_alias("P2048", "P2049")
semantic.is_disjoint("P2048", "P2049")
semantic.is_maintenance_disjoint("P2048", "P2049")
semantic.get_coherence_domain("P2048")
semantic.get_layout("Optional<ptr<i32>>")
semantic.get_optional_encoding("Optional<ptr<i32>>")
semantic.get_proof_obligations("F2048")
semantic.get_verification_status("F2048")
```

Report the predicate, assumptions, source, applicable interval, revision and target. A property can be proven, disproven or unknown. A failed search is unknown. A conservative May result permits overlap in the analysis and does not prove that two addresses actually coincide. Keep a check, fall back to a safe implementation or diagnose an unmet requirement. An agent must never treat omitted information as permission to optimize.

## Access obligations

For an ordinary load, establish all of the following along each reachable path.

1. The source allocation and mapping remain live and the loan authorizes a read.
2. The complete byte footprint lies within B. Compute products, offsets and ends without wrapping.
3. The effective address meets alignment requirements and the selected instruction can reach that address space.
4. The location holds an initialized, valid value. Copying is permitted for the requested operation.
5. Aliasing, synchronization, visibility and outstanding leases allow this use.

For a store, check write access and replacement or initialization obligations. Check [value contracts on the affected storage](../language/range-contracts.md#writes-through-aliases) as well. A proof that the address is in bounds says nothing about whether the new value is allowed. For an explicit unaligned operation change only the alignment requirement. A claim such as `@requires(p.contains(0sz, count))` describes a required range. It cannot grant a borrow or manufacture a valid foreign allocation. The caller must establish the condition. A check at entry can cover subsequent uses only while its facts remain valid.

### A range contract at a call boundary

```text
@requires(count >= 0sz)
@requires(src.contains(0sz, count))
@requires(dst.contains(0sz, count))
@noalias(src, dst)
fn copy_range(src: ptr<i32>, dst: ptr<i32, write>, count: isize) -> unit {
    for i in 0sz..<count {
        dst.offset(i).store(src.offset(i).load())
    }
}
```

For eight initialized source elements and eight writable destination slots in separate allocations, count 8 permits eight copies and count 9 violates the contract. Count 0 permits an end cursor and performs no access. Each temporary destination reborrow ends after the store. A checked entry path verifies any unresolved, dynamically checkable preconditions. A caller that proves them can avoid duplicate checks.

For a temporary, record the [cleanup boundary and each dependent result or lease](../reference_manual/borrow-lifetimes.md). Check that all uses fit, including device accesses after a host call has returned. A proof about a host pointer's current bits alone cannot discharge these obligations.

## Optimization and evidence

| Transformation | Evidence to retain |
| --- | --- |
| Eliminate a bounds check | A dominating check or range proof covers every accessed element and remains valid |
| Widen a load | The entire footprint is permitted, including the last active lane and any unmasked tail |
| Share an address calculation | A common machine address can serve multiple paths. Retain each loan, authorized interval and access mode. [The element and array cursors](../language/arrays.md#same-location-different-bounds) can compare equal while only one permits a neighboring read. |
| Reuse a load | No intervening write or visibility event can change the observed value |
| Version a loop | A sound runtime disjointness test selects a fast path. The overlap path preserves original order and semantics. |
| Remove or merge maintenance | Equivalent visibility, ordering and side effects for every affected granule and observer |
| Omit padding stores | No permitted byte view, export or foreign observation can tell the difference |
| Elide pointer metadata | All queries, checks and ABI-observable values remain reconstructible or unobservable |

For example, one check can protect a loop over [0, count) given a stable initialized borrow and a valid signed count. An unrolled tail still needs a mask or scalar cleanup. A runtime alias guard may version a loop whose contract permits overlap. If the caller promised `@noalias`, discovering an overlap violates that contract. An alternative loop cannot erase the violation.

AIR should preserve storage origin, intervals, loans, address paths and effects through lowering. A debug runtime may associate a generation with each allocation and compare it on use after reuse or remapping. This aids diagnosis. It cannot prevent reclamation between the comparison and the access. Keep the actual lifetime protection.

ASC can share dynamic bounds or eliminate statically redundant fields internally. An array element, stored pointer, exposed structure or published call interface must obey the selected target layout and [ABI](calling-conventions.md). Neither a universal three-word pointer nor a universal one-word pointer follows from the semantic model.

For atomic operations, [optimization and evidence](atomic-optimization.md) also cover the original modification order, synchronization, external observers, volatile transactions and progress guarantees. Range disjointness is only one part of the proof.

## Verification budgets

Verification effort and optimization level are independent. The following grades are proposed work budgets. They describe intended coverage. An actual claim needs recorded evidence for a specific property and build.

| Grade | Proposed focus |
| --- | --- |
| V0 | Mandatory typing, ownership, access checks and required runtime safeguards |
| V1 | Local bounds, range propagation and constant facts |
| V2 | Preconditions, postconditions, escape summaries and resource contracts |
| V3 | Functional properties, invariants and specified numerical error bounds |
| V4 | A proof chain through lowering to a stated machine and environment model |

A lower budget cannot switch off promised safety. Preserve necessary runtime checks where the contract permits them. Reject violations already established. If a property requires a static proof and evidence is missing, fail the required check. Clearly separate assumed foreign obligations from proved results. An unsafe boundary records who is responsible and what they guarantee.

For example, a future `asc build --verify=1` could produce checked development code while `asc verify --level=3 --background` works on a pinned revision. A mandatory function requirement such as `@verify(level = 3)` still gates any deliverable that claims to satisfy it. A tool should distinguish pending, proved, failed, unknown and stale work. A timeout does not disprove a property.

Reuse proof results only for matching dependencies, including the body, contract, callees, target configuration, alias overrides, layout, arithmetic policy and checker version. A runtime mapping predicate needs a checked guard or a justified assumption for each applicable instance. Recheck a proposed proof with an independent checker before accepting it. A changed revision must never inherit an unrelated success flag.

## Regression cases for a future compiler

| Input or edit | Expected observation |
| --- | --- |
| Replace `p.offset(8sz)` with `p.offset(9sz)` on eight elements | Reject movement. At 8 only the load is invalid. |
| Copy an optional containing an exclusive resource | Require an explicit transfer, even if the current value is absent |
| Insert `take()` between a presence test and `value()` | Invalidate the earlier presence fact |
| Move a resize before the last use of a derived pointer | Diagnose both the invalidation and the later use |
| Change a platform alias fact from No to May | Recheck dependent load reuse and any cached proof |
| Split at byte 64 with 128-byte maintenance granules | Data ranges disjoint, maintenance footprints overlap |
| Time out while waiting for a device | Keep the lease until actual completion |
| Return an address of a local from an opaque helper | Require an adequate escape summary or reject the borrow |
