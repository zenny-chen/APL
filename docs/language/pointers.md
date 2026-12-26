# Bounded and raw pointers

[Type system](type-system.md) · [Ownership](ownership.md) · [Optional](optional.md) · [Address spaces](memory-domains.md) · [Compiler checks](../compiler/memory-verification.md)

**Design direction.** A resource owns storage. A bounded pointer borrows access to a region of that storage. An address alone carries neither an ownership right nor permission to access a region. AL expresses pointer operations with named methods. All AL examples here are design sketches.

## Choosing a representation

| Form | Meaning | What the caller must establish |
| --- | --- | --- |
| `Array<T, N>` | Owner of a fixed number of elements | A valid element type and extent |
| `Buffer<T>` | Owner of a dynamic allocation | Initialization and release of its live elements |
| `Slice<T>`, `MutSlice<T>` | Borrowed contiguous view | A live backing owner and appropriate access |
| `ptr<T>` | Non-null bounded pointer, read-only by default | A valid borrow and a permitted access at the current position |
| `ptr<T>?` | Absence or a bounded pointer | Establish presence before using the pointer |
| `rawptr<T>` | Target address, possibly `null` | Explicit `unsafe` for raw memory access and evidence for any safe re-entry |

Arrays use indexing and never decay implicitly. A borrow from a container refers to its elements. Borrowing the array object itself gives a different type. `Array<ptr<i32>, 8>` holds eight pointers. `ptr<Array<i32, 8>>` points to an entire array and one step spans that array. See [empty arrays and nesting](arrays.md#empty-arrays-and-nesting) for the distinction between a zero-element view and an array object.

## Construction and access

```text
let a: i32 = 65535i32
let p = ptr<i32>(a)                  # Borrow the object
let q = p.cast<i8>(0sz, 4sz)         # Four representation bytes
let t = ptr<i8>(a, (0sz, 2sz))       # Only the first two bytes
let bad = ptr<i8>(a)                 # Error. Explicit target bounds required.
```

Construction from a matching addressable object infers one element. `a.as_ptr()` supplies the same read access. The source must outlive the borrow. The integer in `a` is never interpreted as an address. A different element type requires explicit destination element bounds and the same checks as a [cast](#narrowing-and-reinterpretation).

Use `ptr<T, Access, Space, Exclusivity>` to express independent constraints. The short form uses read access and a shared borrow. Ordinary writable borrows are exclusive by default. Examples omit the space when it follows unambiguously from the program environment. Exact defaults for target profiles and spelling of explicit sharing remain proposals.

| Binding | May rebind the pointer? | May write through it? |
| --- | --- | --- |
| `let p: ptr<T, read>` | No | No |
| `var p: ptr<T, read>` | Yes | No |
| `let p: ptr<T, read_write>` | No | Yes, subject to the borrow |
| `var p: ptr<T, read_write>` | Yes | Yes, subject to the borrow |

A `write` pointer cannot perform ordinary loads. `as_mut_ptr()` requires mutable access to the source. A read-only path does not freeze the allocation. An immutable storage guarantee forbids all writes during its stated interval, including writes through other mappings.

`ptr<T>`, `Array<T, N>`, `Slice<T>`, `MutSlice<T>` and `Buffer<T>` require a positive element stride and an eligible object type. Reject `ptr<unit>`, `ptr<never>`, `Array<unit, N>` and `Array<never, N>` even when N is zero. A `unit` binding has no address. [Raw byte addressing](#raw-addresses-and-foreign-storage) remains available.

## Position and bounds

For a fixed-stride view let S be `bytewidth(T)`, including padding. In allocation-relative bytes, the authorized interval is [B, E) and the position is O, with B ≤ O ≤ E. Endpoints are element boundaries for the typed view.

- `bytebnd()` returns `(B - O, E - O)`.
- `elembnd()` returns `((B - O) / S, (E - O) / S)`. Both divisions are exact.
- Both results are pairs of `isize`. The lower endpoint is inclusive and the upper endpoint exclusive for access.
- `contains(l, u)` tests whether the ordered range [l, u) lies inside the element bounds. `contains_bytes(l, u)` uses bytes. Require lower ≤ l ≤ u ≤ upper. Empty ranges are permitted at either end. Neither test establishes lifetime, initialization or write permission.

```text
fn sample(data: Slice<i32>) -> i32 {
    # Caller supplies eight initialized elements.
    let p = data.as_ptr()
    let q = p.offset(2sz)
    let (lo, hi) = q.elembnd()
    let end = p.offset(8sz)
    end.offset(-1sz).load()
}
```

For input values 10 through 17 this returns 17. The source pointer keeps its position. The following table assumes four-byte `i32` storage.

| Expression | Element bounds | Byte bounds | Result of an immediate load |
| --- | --- | --- | --- |
| `p` | (0, 8) | (0, 32) | 10 |
| `q` | (−2, 6) | (−8, 24) | 12 |
| `q.offset(-2sz)` | (0, 8) | (0, 32) | 10 |
| `end` | (−8, 0) | (−32, 0) | Error |
| `end.offset(-1sz)` | (−7, 1) | (−28, 4) | 17 |

`offset(n)` computes O + n × S without changing B or E. Given element bounds (l, u), movement accepts l ≤ n ≤ u. A load at that displacement requires l ≤ n < u. Reject `q.offset(-3sz)` before any load. The sole element movement spelling is `offset`. Negative values move backward. For exclusive access see [reborrowing](ownership.md#reborrowing-and-splitting).

A successful [array element lookup](arrays.md#same-location-different-bounds) borrows one slot. A whole-array borrow moved to the same position retains its wider bounds.

A one-past pointer retains provenance and can move back. An empty view has bounds (0, 0), accepts only a zero displacement and never grants element access. Neither case means `none`. Proposed queries `is_begin()`, `is_end()` and `is_empty()` test the cursor against B, the cursor against E, and B against E respectively.

All size products, conversions, endpoint calculations and differences used for safety are checked in mathematical integers before materializing machine values. Reject an unrepresentable result. Ordinary AL wrapping arithmetic cannot establish validity. A target profile must specify the largest representable span. Never truncate a bound to fit a narrower address space.

## Narrowing and reinterpretation

`p.cast<U>(l, u)` preserves O. With D = `bytewidth(U)`, require l ≤ 0 ≤ u and

```text
B <= O + l * D <= O <= O + u * D <= E
```

The two outer computed addresses become the new authorized interval. This permits an end cursor. Recheck alignment and type accessibility. Derivation can preserve or narrow the physical interval, permissions and lifetime. It cannot change the underlying storage or promote a shared loan to an exclusive one. A new borrow from the owner may establish fresh authority after old loans end.

```text
let a = 65535i32
let p = a.as_ptr()
let half = p.cast<u8>(0sz, 2sz)
let bad = half.cast<i32>(0sz, 1sz)    # Error. Four bytes exceed the two-byte view.
let bad_write = half.store(1u8)       # Error. Source was read-only.
```

A byte view of an initialized scalar can inspect its defined representation with `u8` or `i8`. Byte order follows the layout. Equal size alone does not grant permission to interpret arbitrary data as a valid object. A write must preserve value validity, ownership, any specified padding and [range contracts on the underlying objects](range-contracts.md#writes-through-aliases). For a partial write, establish the invariant for each complete affected value. General type punning and unrestricted byte writes into resource handles are excluded. [Scalar bitcast](conversions.md#scalar-bitcast) cannot synthesize pointer authority.

A proposed `as_readonly()` delegates only read access from a readable loan. There is no inverse permission upgrade. `p.restrict_bounds(l, u)` can express same-type narrowing. Its spelling is optional because a same-type cast can impose the same restriction.

[Object alignment](alignment.md#static-alignment-queries) and [the lifetime of a temporary owner](temporary-objects.md) survive as separate proof obligations through every derivation. A typed access checks the complete footprint, effective address alignment, lifetime, initialization appropriate to the operation, representation, permissions, address space and outstanding loans. A proposed `load_unaligned<U>()` or `store_unaligned<U>(value)` relaxes alignment alone. A backend can lower an ordinary unaligned access to byte operations only when that preserves its semantics, including byte order and permitted access widths. Do not silently split device-register accesses. A proposed `is_aligned(n)` tests the effective address. Bounds alone cannot answer a general `can_load()` or `can_store()` query. Those queries would also require the relevant validity, permissions and initialization information. An arbitrary byte step must not create an invalid typed cursor. Use a byte view or raw byte addressing.

[Access Constraint Monotonicity](access-modes.md#access-constraint-monotonicity) also applies to a cast, including a width change. Preserve atomic and volatile obligations. Recheck [atomic alignment](../compiler/atomic-lowering.md#alignment-and-granularity) and suspend incompatible loans over the affected bytes.

## Provenance and comparisons

Track the originating storage through offsets, subviews, casts, calls and captures. Different allocations can reuse an address. An address at the end of one range can numerically equal the start of another. Neither fact transfers a borrow.

| Operation | Meaning |
| --- | --- |
| `p.same_storage(q)` | Same live backing storage identity, even through views |
| `p.same_location(q)` | Same storage and current position in common coordinates |
| `p.overlaps(q)` | Authorized byte intervals intersect in at least one byte |
| `==`, `!=` | Current location equality or inequality for compatible pointers, independent of bounds |
| `<`, `<=`, `>`, `>=` | Require a common ordered storage coordinate system and compatible pointers |
| `p.byte_distance_to(q)` | Signed displacement from p to q within common storage |
| `p.distance_to(q)` | Signed displacement in compatible elements, requiring exact divisibility |

For `q = p.offset(2sz)` above, the distances are 8 bytes and 2 elements. The pointers share storage and overlap but have different positions. A narrowed pointer can compare equal to its source without gaining any of its lost permissions. No implicit pointer/integer comparison or pointer subtraction is provided.

Comparisons across mappings need a common identity and coordinates. Require a supported query or a diagnostic when the target cannot supply them. Unknown alias information never proves disjointness. [Address-space conversion](memory-domains.md#address-space-conversion) is independent of element casts.

## Raw addresses and foreign storage

```text
let opaque: rawptr<unit> = null
# Given an actual foreign address with an aligned i32 object starting at byte 16
unsafe {
    let base = rawptr<unit>.from_address(address)
    let slot = base.offset_bytes(16sz).cast<i32>()
    let value = slot.load()
}
```

The sketch assumes a target with integer-address conversion and a readable aligned object at the resulting location. `rawptr<unit>` supports opaque address passing, byte offsets and explicit raw casts. Reject element offsets, loads and stores on that type. A slot containing a raw pointer has positive size, so `ptr<rawptr<unit>>` can be valid. Reading the slot grants no right to dereference its contents safely.

Raw dereferences, raw address reconstruction and unchecked entry into the safe system require `unsafe`. Copying a raw pointer never extends storage lifetime. `ptr<i32>(address)` cannot reconstruct a pointer from an integer value. When borrowing an addressable `i32` object, the expression borrows that object itself.

An allocator known to ASC can supply bounds dynamically. In `ptr<T>(buffer, (0sz, count))`, check the requested extent against the allocation, initialization and caller rights. Converting a foreign address requires a trusted binding contract or explicit unsafe responsibility for provenance, extent, lifetime, permissions, alignment and representation. A supplied length alone proves none of them. Preserve these assumptions in [ASIL](../compiler/memory-verification.md).
