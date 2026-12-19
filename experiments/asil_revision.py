"""Prototype the README's revision-42 matmul query. Run with Python 3.8+.

Each view records exactly which inputs it read. Revision numbers order
snapshots, while dependency comparisons identify what needs rechecking.
This model assumes stable symbol IDs and complete immutable snapshots.
It does not parse AL or decide whether a proposed schedule is legal.
"""
from dataclasses import dataclass, replace
import unittest


@dataclass(frozen=True)
class Symbol:
    revision: int
    symbol_id: str = "F1024"
    contract: str = "C1024"
    algorithm: str = "A1024"
    cpu: str = "vectorize columns"
    gpu: tuple = (16, 16)


VIEWS = {
    "caller": ("contract",),
    "reference": ("contract", "algorithm"),
    "CPU": ("contract", "algorithm", "cpu"),
    "MyGPU": ("contract", "algorithm", "gpu"),
}


def query(symbol, view):
    values = tuple(getattr(symbol, key) for key in VIEWS[view])
    return symbol.revision, symbol.symbol_id, values


def stale(before, after):
    if after.revision <= before.revision:
        raise ValueError("expected a newer snapshot")
    return {v for v in VIEWS if query(before, v)[1:] != query(after, v)[1:]}


class SnapshotTests(unittest.TestCase):
    old = Symbol(42)

    def test_tile_edit_preserves_caller_and_cpu(self):
        new = replace(self.old, revision=43, gpu=(32, 8))
        self.assertEqual(query(new, "MyGPU"), (43, "F1024", ("C1024", "A1024", (32, 8))))
        self.assertEqual(stale(self.old, new), {"MyGPU"})

    def test_algorithm_edit_preserves_only_caller(self):
        new = replace(self.old, revision=43, algorithm="A1025")
        self.assertEqual(stale(self.old, new), {"CPU", "MyGPU", "reference"})

    def test_contract_edit_requires_rechecking_pending_proposal(self):
        new = replace(self.old, revision=43, contract="C1025")
        self.assertEqual(stale(self.old, new), set(VIEWS))

    def test_new_symbol_cannot_reuse_another_symbols_results(self):
        new = replace(self.old, revision=43, symbol_id="F1025")
        self.assertEqual(stale(self.old, new), set(VIEWS))

    def test_out_of_order_reply(self):
        with self.assertRaises(ValueError):
            stale(self.old, Symbol(41))


if __name__ == "__main__":
    unittest.main()
