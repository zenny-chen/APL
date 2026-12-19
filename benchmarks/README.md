# Benchmarks

[Repository layout](../README.md#repository-layout) · [Contribution guidelines](../README.md#contributing)

This directory is reserved for reproducible measurements of compiler, tooling and generated code performance. No benchmark suite has been added yet.

A benchmark should identify the question, baseline and candidate. Include enough information for another contributor to repeat the comparison.

- Record the revision, hardware, software versions, compiler options and input sizes.
- Check correctness before timing. Describe warm-up, repetitions, timing boundaries and synchronization.
- Report units, a summary statistic and variation. Separate measured results from estimates.

For example, the [AIR encoding experiment](../experiments/README.md#air-encoding) counts bytes for two records. A decoding benchmark could use a published mix of shapes, verify identical decoded operations and report operations per second on the same machine.
