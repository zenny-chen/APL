# Compiler and toolchain source

[Repository layout](../README.md#repository-layout) · [ASC design](../README.md#asc-compiler)

This directory is reserved for implementations of the AL front end, ASIL queries, AIR transformations, target backends and supporting tools. The project is still in the design stage. There is no compiler build command yet.

A useful first contribution could implement one path through the [matrix product](../README.md#al-source-language), such as checking that the two input tensors agree on their reduction dimension.

When adding a component, document its inputs, outputs, build command and supported subset. Link the design note and include a focused [test](../tests/README.md). Standalone models that explore competing designs belong in [experiments](../experiments/README.md).
