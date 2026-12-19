# Conformance and regression tests

[Repository layout](../README.md#repository-layout) · [Diagnostics](../docs/compiler/diagnostics.md)

This directory is reserved for tests of implemented language and toolchain behavior. The current [Python experiments](../experiments/README.md#run-all-three) carry their own checks. There is no project-wide test runner yet.

For each test, identify the rule or regression, give the smallest input that exercises it and state the expected value, diagnostic or observable effect. Document the command and any target requirements.

For example, the [integer conversion rules](../docs/language/conversions.md#reference-values) give three useful cases for the same input. Converting `-1i32` to `u8` yields 255 with wrapping, 0 with saturation and overflow with a checked conversion. A future test can compare compile-time and runtime results for all three.
