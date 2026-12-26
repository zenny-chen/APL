# Structs and type identity

[Type system](type-system.md) · [Array constructors](arrays.md#two-call-shapes) · [Function signatures](functions.md) · [ASC and ASIL](../compiler/semantic-analysis.md#aggregate-types-and-initializers)

**Partial design.** This chapter records the decisions on identity, initialization and use in signatures. The [placeholders](#remaining-struct-design) track work for the full struct design.

## Named declarations

A named struct or class has **nominal identity**. Compare the resolved declaration, including its defining module and any generic arguments. Importing the same declaration through two paths preserves identity. Two independent declarations with the same spelling and members remain distinct, as do `graphics.Texture` and `compute.Texture`.

```text
struct Point {
    x: i32
    y: i32
}

let point = Point {
    y = next_id(),
    x = next_id()
}
```

A named struct already has a declared member order. Designators may supply its fields in another order. Bind each initializer by member name and evaluate it once in **source order**. If the calls return 1 and 2, `point.y` is 1 and `point.x` is 2. The declaration still lists x before y. The target layout follows the type declaration and applicable layout rules. ASC must preserve that evaluation order even if it rearranges the final stores.

```text
let descriptor = TextureDescriptor {
    width = 1920u32,
    height = 1080u32,
    format = PixelFormat.rgba8,
    mip_levels = 1u32
}
```

Assume the corresponding type and format are in scope. Member designators belong to the struct initializer. Function calls remain [positional](functions.md#from-declaration-to-call).

A type name and an object name answer independent questions. Both named and anonymous struct results obey the [temporary lifetime rules](temporary-objects.md). A view in a field cannot extend the lifetime of the storage it references.

## Anonymous signatures

**An anonymous struct initializer simultaneously constructs a value and defines its structural type.** Its ordered members supply the implicit signature `struct { member0: Type0; member1: Type1 }`. Compare the resolved types, including any nested aggregate structure.

```text
var a = struct { width = 1920u32, height = 1080u32 }
let b = struct { width = 3840u32, height = 2160u32 }
let c = struct { height = 1080u32, width = 1920u32 }
let d = struct { width = 1920i32, height = 1080i32 }

a = b     # OK. Both have the same ordered signature.
a = c     # Error. First member is height instead of width.
a = d     # Error. Member types differ.
```

The inferred type of `a` is `struct { width: u32; height: u32 }`. Both `a` and `c` are valid independently. ASC cannot permute an anonymous literal to satisfy a destination annotation, function parameter or overload candidate.

| Part of an anonymous value | Effect on type identity |
| --- | --- |
| Member count, names and order | Must match exactly |
| Member types | Compare recursively after expanding [transparent aliases](type-system.md#transparent-type-aliases) |
| Named member type | Retain its nominal identity, even within nested anonymous types |
| Initializer values | Irrelevant once the types are established |
| Source file, enclosing function, module of the literal | Irrelevant once names resolve |
| Local type table number or machine offsets | Insufficient evidence of type equality |

Equal signatures permit direct assignment across scopes and modules. The destination must still be writable, and [copy, move and lifetime rules](ownership.md) still apply. An anonymous result used in a public signature is visible through that signature without introducing a module-level type name. Reordering its fields changes the public interface.

## Transparent aliases

```text
type Dimension = u32
type Resolution = struct { width: Dimension; height: Dimension }

let ok: Resolution = struct { width = 800u32, height = 600u32 }
let bad: Resolution = struct { height = 600u32, width = 800u32 }
```

`Resolution` abbreviates the type of `ok`. Its alias does not change the order inferred for `bad`. Diagnose the assignment with the expected and actual signatures.

```text
error: incompatible anonymous struct signature
expected: struct { width: u32; height: u32 }
   found: struct { height: u32; width: u32 }
note: expected width as the first member, found height
```

A declaration such as `struct PixelSize { width: u32; height: u32 }` creates a fresh nominal type. A separate `struct PhysicalSize` can require the same two fields and still prevent accidental substitution of physical dimensions for pixels.

## Function interfaces

Anonymous types can appear directly in parameter and result positions. These examples show signatures only.

```text
fn sincos(x: f32) -> struct { sin: f32; cos: f32 }
fn area(size: struct { width: u32; height: u32 }) -> u32
```

```text
let components = Math.sincos(angle)
let x = components.cos
let y = components.sin
let pixels = area(struct { width = 640u32, height = 480u32 })
```

Assume `Math` makes the first function available. The editor can offer `sincos` under `Math.` and `sin` and `cos` under `components.` without inventing a public `SinCosResult`. An [overload key](overloading.md#what-distinguishes-declarations) includes each ordered argument type. Member names in an anonymous parameter type matter even though the parameter's own name does not. A change only to a return type cannot distinguish overloads.

See the [one- and two-argument array constructors](arrays.md#two-call-shapes) for a complete example. The call receives one struct value or two separate arguments. It never spreads fields into parameters implicitly.

## Remaining struct design

These placeholders establish no additional language features.

| Topic | Decisions still needed |
| --- | --- |
| Declarations and scope | Full grammar, visibility, methods, recursive types and generic declarations |
| Member defaults and updates | Omitted or repeated fields, default expressions and updating from another object |
| Destructuring and ownership | Binding syntax, partial moves, borrowing and cleanup after failure |
| Representation | Alignment, packing, padding, layout attributes that affect identity and foreign ABI guarantees |
| Classes | Class-specific construction, semantics and relationship to structs beyond nominal identity |
