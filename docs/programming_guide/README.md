# Astra Programming Guide

[Project](../../README.md) · [Compiler Reference Manual](../reference_manual/README.md) · [Language design notes](../../README.md#language-design-notes)

Use this guide to write AL, choose an operation and understand what happens at a boundary. The examples follow the current design draft. The first chapters cover fixed arrays. The [language notes](../language/arrays.md) record the detailed rules and open questions.

## Contents

| Chapter | Task |
| --- | --- |
| [Index a lookup table](array-indexing.md) | Construct a table, choose between `[]` and `get`, and spot a lossy conversion. |
| [Borrow or replace an element](array-borrows.md) | Update one slot, traverse a wider region or exchange a resource without leaving a hole. |
| [Pass a row and update a grid](array-values.md) | Choose a value or borrow, preserve the shape and check a layout assumption. |
| [Keep an input alive through its last use](borrow-lifetimes.md) | Use a temporary safely and refill an input while the GPU runs. |

## Reading and publishing

For a human reader, start with a task and follow the examples through the expected results. For an SI agent, load the linked Markdown chapter for the task. Follow a rule link when the decision depends on a detail such as loan lifetime or integer width. Each chapter includes its own assumptions.

The **planned single-file HTML guide** will use the Contents table as its reading order and each chapter's headings for a left-hand navigation index. Keep one Markdown source per topic. Use the filename stem and heading to distinguish fragment links across chapters. Examples and navigation should work offline.
