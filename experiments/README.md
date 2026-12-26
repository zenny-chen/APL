# APL experiments

[Project overview](../README.md) · [Repository layout](../README.md#repository-layout) · [Contributing](../README.md#contributing)

Choose the [matrix experiments](#run-all-three), [domain dispatch and search](#domain-dispatch-and-search), [statement boundaries](#statement-boundaries), [aggregate semantics](#array-initialization-and-struct-identity), [array access](#array-access), [array lifetimes](#array-values-and-lifetimes) or [unsigned range iteration](#unsigned-range-iteration). Each runs independently with its language's standard library. The results describe these models. The AL grammar, ASC implementation and AIR wire format remain open to revision.

## Matrix product

Three Python programs explore different questions about the same matrix product.

### Run all three

Use Python 3.8 or later from the repository root. On Windows, use `py -3` in place of `python3` if you use the Python launcher. No GPU or installed Astra toolchain is required.

```sh
python3 experiments/profile_limits.py -v
python3 experiments/asil_revision.py -v
python3 experiments/air_encoding.py
```

The first two commands report **4** and **5** passing tests. The third prints two pairs of byte counts and exits successfully after rejecting four invalid records.

For a combined report on the nine matrix tests, six [domain tests](#domain-dispatch-and-search), nine [boundary tests](#statement-boundaries), ten [aggregate tests](#array-initialization-and-struct-identity) and seven [array access tests](#array-access), run the following command.

```sh
python3 -m unittest discover -s experiments -p "*.py" -v
```

The default discovery pattern skips these filenames. Discovery also skips the checks inside the encoding script's main block, so run that script separately.

### Tile limits

[profile_limits.py](profile_limits.py) checks the [MyGPU schedule](../README.md#al-source-language) against a synthetic device. Under `local_id.yx`, rows map to Y and columns to X. The limits are 16 rows, 64 columns and 256 work-items per group.

| Tile (rows × columns) | Work-items | Result |
| --- | ---: | --- |
| 16 × 16 | 256 | Fits |
| 32 × 8 | 256 | Exceeds Y |
| 8 × 32 | 256 | Fits |
| 8 × 64 | 512 | Exceeds the group limit |

The [reference experiment](../README.md#reference-experiment) checks output coverage. This script checks whether a group shape fits the profile. A tile can pass the coverage test and still exceed an axis limit. Neither check measures execution time.

### ASIL query invalidation

[asil_revision.py](asil_revision.py) models the [editing example](../README.md#editing-and-invalidation) for symbol `F1024`. Start at revision 42 and change one part of the next snapshot.

| Change | Views to recheck |
| --- | --- |
| MyGPU tile only | MyGPU |
| Algorithm only | Reference, CPU and MyGPU |
| Contract or symbol identity | All four, including the caller |

The revision number orders snapshots. The symbol identity and the dependencies read by each view determine reuse. Equal or older revisions are rejected. The model assumes complete snapshots and does not parse source or verify schedule legality.

### AIR encoding

[air_encoding.py](air_encoding.py) encodes one specialized [AIR-H matrix product](../README.md#air-formats) as a compact JSON object and as eight little-endian unsigned 32-bit fields. Both round trips must recover the same operation.

| Input shapes | JSON bytes | Binary bytes |
| --- | ---: | ---: |
| 17 × 5 and 5 × 19 | 98 | 32 |
| 0 × 5 and 5 × 19 | 96 | 32 |

The verifier rejects an incompatible reduction dimension, an incorrect output shape, an unknown opcode and a negative dimension. Both encodings assume `f16` inputs, `f32` output and an external contract table. JSON includes field names. The binary reader knows their order. The counts exclude framing and the contract table, so they cannot predict whole-module size or decoding speed.

## Domain dispatch and search

[domain_dispatch.py](domain_dispatch.py) checks [Morton traversal](../docs/language/ranges.md#ordered-traversal), [dispatch coverage](../docs/compiler/dispatch-order.md#coverage-and-masks) and [first-match semantics](../docs/stdlib/README.md#which-pixel-is-first). Run with Python 3.8 or later from the repository root.

```sh
python3 experiments/domain_dispatch.py -v
```

Expect six passing tests. A mismatch produces a nonzero exit status.

| Input | What the model checks |
| --- | --- |
| All 81 two-dimensional shapes with extents 0–8 and 216 three-dimensional shapes with extents 0–5 | Decode a padded grid and compare the valid visits with a direct sort by interleaved key. Include empty and thin domains. |
| 3 × 2 window at (10, 20) | Restore the origin after clipping. The local keys are 0, 1, 2, 3, 4, 6. |
| 2 × 2 × 2 cube and point (2, 0, 0) | Verify X, Y, Z bit order and the next bit plane. |
| Hits at (2, 0) and (0, 1) | Taking the first issued Morton hit gives the wrong linear answer. A minimum by logical position returns (2, 0). |
| All 65,536 match sets on 4 × 4 | Compare a serial search with a minimum reduction under the opposite issue order for both logical orders, including no match. |
| 1920 × 1080 points, 16 × 16 tiles | Exactly 8,160 valid groups cover all 2,073,600 pixels once, including the partial last tile row. |

The model uses pure predicates, arbitrary-precision integers and explicit clipping. It does not measure hardware locality or model device synchronization, address overflow or target admission.

## Statement boundaries

[statement_boundaries.py](statement_boundaries.py) exercises [line termination](../docs/language/statement-termination.md) at a single token boundary. Run with Python 3.8 or later from the repository root.

```sh
python3 experiments/statement_boundaries.py -v
```

Expect nine passing tests. A mismatch produces a nonzero exit status. Cases cover maximal munch, LF and CRLF, nested comments, attribute adjacency, operator roles, calls and tuples, a lambda inside a call, control transfers, statement separators and closing braces.

The experiment scans a small token subset. Each call to `at` supplies source text, the index of the next token, the [parser context](../docs/compiler/line-boundaries.md#decision-procedure) and the expected boundary decision. For example, `a >` before a line break requires an operand, while `type T = Pair<u8>` can end. A real parser must establish these roles and validate what follows. Full grammar recognition, block result typing and generated code remain future ASC work.

## Array initialization and struct identity

[aggregate_semantics.py](aggregate_semantics.py) models [array initialization](../docs/language/arrays.md) and [struct signatures](../docs/language/structs.md). Run with Python 3.8 or later from the repository root.

```sh
python3 experiments/aggregate_semantics.py -v
```

Expect ten passing tests. The [three-call example](../docs/language/arrays.md#evaluation-and-validation) produces four copies each of 1, 3, 2 and 3 in that order. Assigning the same index twice must fail even when both values equal the fill. For lengths 0 through 8, the model compares range expansion with pointwise membership for 61,332 ordered pairs of intervals. Each endpoint varies from zero through the length, with both upper endpoint modes.

The other cases cover empty arrays, partial cleanup, field order, nested nominal identity and transparent aliases. A mismatch returns a nonzero status. The model uses scalar values and resolved field types. Parsing, static ownership proofs, target layout and generated code remain future ASC work.

## Array access

[array_access.py](array_access.py) checks [index lowering](../docs/reference_manual/array-indexing.md) and [element loans](../docs/reference_manual/array-borrows.md). Run with Python 3.8 or later from the repository root.

```sh
python3 experiments/array_access.py -v
```

Expect seven passing tests. A mismatch produces a nonzero status. For each signed and unsigned 8-bit and 16-bit index, compare the remaining checks after range analysis against exact membership at nine extents (0, 1, 127, 128, 255, 256, 257, 32768 and 65536). This covers 1,184,256 index and extent combinations.

At length 256, the integer 4294967297 must fail a direct access while its explicit conversion to `u32` selects slot 1. An element loan at position 5 cannot read position 6 even when the cursor obtained through the whole array can. Additional cases cover diagnostic provenance, empty lookups, side effects, byte displacements and replacement failure.

The model assumes resolved source operations and one live backing allocation per cursor example. It tests observable decisions. Checking real ASC diagnostics across optimization levels, proving loan lifetimes and inspecting generated instructions require a compiler implementation.

## Array values and lifetimes

[array_lifetimes.py](array_lifetimes.py) tests the [fixed-array rules](../docs/language/arrays.md#whole-array-values), [cleanup boundaries](../docs/language/temporary-objects.md) and [input leases](../docs/language/escape.md#staged-completion). Run from the repository root with Python 3.8 or later.

```sh
python3 experiments/array_lifetimes.py -v
```

Expect ten passing tests and nonzero status on a mismatch. A 33 × 9 matrix with a 64-byte base and four-byte elements gives the last element 32-byte alignment with only four bytes left. `[0, 9]` must fail even though `[1, 0]` is legal. The traversal cases enumerate early exits and ownership transfers for lengths zero through eight.

A source may be reused after a verified DMA release while the kernel still holds its private copy. Add an overlapping second reader and the same overwrite must fail. A timeout or a release observed only in a later statement cannot cover a temporary's cleanup. The Python traces use resolved types, known aliases, mapped storage and supplied event evidence. They do not parse AL, test a real device or verify the target's cache protocol.

## Unsigned range iteration

[range_iteration.cpp](range_iteration.cpp) tests one [loop lowering](../docs/compiler/loop-expansion.md#range-lowering) for ascending `u8` ranges. It compares a byte cursor and a remaining-distance test with a wider reference sequence at every visit and checks termination. Only the reference needs an exclusive limit of 256 for a closed range ending at 255.

Run from the repository root with a C++17 compiler and an eight-bit `std::uint8_t`. The second build also requires GCC's undefined behavior sanitizer.

```sh
g++ -std=c++17 -Wall -Wextra -Werror -O0 experiments/range_iteration.cpp -o /tmp/apl-range-debug
/tmp/apl-range-debug
g++ -std=c++17 -Wall -Wextra -Werror -O2 -fsanitize=undefined -fno-sanitize-recover=all experiments/range_iteration.cpp -o /tmp/apl-range-check
/tmp/apl-range-check
```

The closed range from 254 to 255 with step 1 must visit both values. The half-open form visits only 254. Step zero must be rejected, including for an empty range. The program checks all 256 lower bounds, 256 upper bounds, 256 steps and both endpoint modes. Both builds should print the same line.

```text
33423360 valid, 131072 zero-step rejections
```

Any mismatch prints the failing inputs and returns a nonzero status. This experiment checks unsigned traversal arithmetic. The [control-flow traces](../docs/compiler/loop-expansion.md#control-flow-traces), [contract checks](../docs/language/range-contracts.md) and target code generation remain cases for a future ASC implementation.

## Add an experiment

1. Link the design question to the relevant proposal and state the assumptions.
2. Give a command that runs from the repository root, including any dependencies.
3. Include a small input, the expected result and a case that should fail. Make unexpected results produce a nonzero exit status.
4. Explain what the result establishes and what remains untested. List the new command and link to the script in this guide.

Keep checks for the model next to the experiment. When an implementation exists, capture its required behavior in [tests](../tests/README.md). Put repeatable performance measurements in [benchmarks](../benchmarks/README.md).
