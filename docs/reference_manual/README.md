# Astra Compiler Reference Manual

[Project](../../README.md) · [Programming Guide](../programming_guide/README.md) · [Language design notes](../../README.md#language-design-notes)

This manual is for compiler implementers and SI agents working on ASC. It maps AL operations to the facts needed for analysis, lowering and verification. The language notes define the behavior. The implementation strategies here are examples for a future compiler.

## Contents

| Chapter | Implementation question |
| --- | --- |
| [Check and lower an array index](array-indexing.md) | Which value enters the bounds check? What evidence removes each comparison? Which arithmetic can use a narrower register? |
| [Lower an element borrow or replacement](array-borrows.md) | What authority accompanies an address? When does a slot remain initialized after a transfer? |
| [Lower fixed arrays without losing shape](array-values.md) | What must hold before flattening, copying, comparing or widening a load? |
| [Verify temporary owners and asynchronous leases](borrow-lifetimes.md) | Which obligations remain on each exit and what must ASIL and AIR retain? |

## Reading and publishing

Load one Markdown chapter for a compiler task. Each gives the inputs, legality conditions, implementation choices and regression cases. Follow the links to [diagnostics](../compiler/diagnostics.md), [memory verification](../compiler/memory-verification.md) or [runnable experiments](../../experiments/README.md) for more detail.

The **planned single-file HTML manual** will follow the Contents order. Build a left-hand index from chapter titles and section headings, prefix fragment IDs with the chapter filename stem and rewrite links between chapters accordingly. Keep the chapters usable independently and make the navigation work offline.
