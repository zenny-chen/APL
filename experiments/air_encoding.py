"""Run with Python 3.8+ to print the byte count of each encoding.

The example specializes README tensor.matmul to concrete shapes. Both
formats encode one operation with implicit f16 inputs and f32 output.
Each carries the opcode, contract index, two input shapes and result
shape. The fixed record needs a shared schema. JSON retains field names.
Neither size includes a transport envelope or external contract table.
These are experimental formats, with no change to existing tools.
"""
import json
import struct
from typing import NamedTuple


class Matmul(NamedTuple):
    opcode: int
    contract: int
    a_rows: int
    a_cols: int
    b_rows: int
    b_cols: int
    c_rows: int
    c_cols: int


RECORD = struct.Struct("<8I")


def verify(op):
    if any(type(n) is not int or not 0 <= n < 2**32 for n in op):
        raise ValueError("expected unsigned 32-bit fields")
    if op.opcode != 1 or op.contract != 1024:
        raise ValueError("unknown operation or contract")
    if (op.a_cols != op.b_rows or op.c_rows != op.a_rows
            or op.c_cols != op.b_cols):
        raise ValueError("incompatible tensor shapes")
    return op


def compare(op):
    verify(op)
    text = json.dumps(op._asdict(), separators=(",", ":")).encode("utf-8")
    binary = RECORD.pack(*op)
    from_text = verify(Matmul(**json.loads(text)))
    from_binary = verify(Matmul(*RECORD.unpack(binary)))
    if from_text != op or from_binary != op:
        raise AssertionError("round trip changed the operation")
    return len(text), len(binary)


if __name__ == "__main__":
    example = Matmul(1, 1024, 17, 5, 5, 19, 17, 19)
    for op in (example, example._replace(a_rows=0, c_rows=0)):
        print(op, "JSON and binary bytes:", compare(op))
    for invalid in (example._replace(b_rows=6), example._replace(c_cols=18),
                    example._replace(opcode=2), example._replace(a_cols=-1)):
        try:
            compare(invalid)
        except ValueError:
            continue
        raise AssertionError("accepted invalid record: %r" % (invalid,))
