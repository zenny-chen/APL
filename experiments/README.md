# APL experiments

[Project overview](../README.md) · [Repository layout](../README.md#repository-layout) · [Contributing](../README.md#contributing)

These small Python programs explore three questions about the same matrix product. Each runs independently using only the Python standard library. The results describe the models in these files. The AL grammar, ASC implementation and AIR wire format remain open to revision.

## Run all three

Use Python 3.8 or later from the repository root. On Windows, use `py -3` in place of `python3` if you use the Python launcher. No GPU or installed Astra toolchain is required.

```sh
python3 experiments/profile_limits.py -v
python3 experiments/asil_revision.py -v
python3 experiments/air_encoding.py
```

The first two commands report **4** and **5** passing tests. The third prints two pairs of byte counts and exits successfully after rejecting four invalid records.

For a combined report on the nine unit tests, run the following command.

```sh
python3 -m unittest discover -s experiments -p "*.py" -v
```

The default discovery pattern skips these filenames. Discovery also skips the checks inside the encoding script's main block, so run that script separately.

## Tile limits

[profile_limits.py](profile_limits.py) checks the [MyGPU schedule](../README.md#al-source-language) against a synthetic device. Under `local_id.yx`, rows map to Y and columns to X. The limits are 16 rows, 64 columns and 256 work-items per group.

| Tile (rows × columns) | Work-items | Result |
| --- | ---: | --- |
| 16 × 16 | 256 | Fits |
| 32 × 8 | 256 | Exceeds Y |
| 8 × 32 | 256 | Fits |
| 8 × 64 | 512 | Exceeds the group limit |

The [reference experiment](../README.md#reference-experiment) checks output coverage. This script checks whether a group shape fits the profile. A tile can pass the coverage test and still exceed an axis limit. Neither check measures execution time.

## ASIL query invalidation

[asil_revision.py](asil_revision.py) models the [editing example](../README.md#editing-and-invalidation) for symbol `F1024`. Start at revision 42 and change one part of the next snapshot.

| Change | Views to recheck |
| --- | --- |
| MyGPU tile only | MyGPU |
| Algorithm only | Reference, CPU and MyGPU |
| Contract or symbol identity | All four, including the caller |

The revision number orders snapshots. The symbol identity and the dependencies read by each view determine reuse. Equal or older revisions are rejected. The model assumes complete snapshots and does not parse source or verify schedule legality.

## AIR encoding

[air_encoding.py](air_encoding.py) encodes one specialized [AIR-H matrix product](../README.md#air-formats) as a compact JSON object and as eight little-endian unsigned 32-bit fields. Both round trips must recover the same operation.

| Input shapes | JSON bytes | Binary bytes |
| --- | ---: | ---: |
| 17 × 5 and 5 × 19 | 98 | 32 |
| 0 × 5 and 5 × 19 | 96 | 32 |

The verifier rejects an incompatible reduction dimension, an incorrect output shape, an unknown opcode and a negative dimension. Both encodings assume `f16` inputs, `f32` output and an external contract table. JSON includes field names. The binary reader knows their order. The counts exclude framing and the contract table, so they cannot predict whole-module size or decoding speed.

## Add an experiment

1. Link the design question to the relevant proposal and state the assumptions.
2. Give a command that runs from the repository root, including any dependencies.
3. Include a small input, the expected result and a case that should fail. Make unexpected results produce a nonzero exit status.
4. Explain what the result establishes and what remains untested. List the new command and link to the script in this guide.

Keep checks for the model next to the experiment. When an implementation exists, capture its required behavior in [tests](../tests/README.md). Put repeatable performance measurements in [benchmarks](../benchmarks/README.md).
