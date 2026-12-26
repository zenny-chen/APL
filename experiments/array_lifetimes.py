"""Small executable oracles for the AL design. Python 3.8+, no parser or GPU."""
from dataclasses import dataclass
from itertools import product
from math import gcd
from struct import pack
import unittest


def nested(leaf, shape):
    """The rightmost extent is the innermost array."""
    for extent in reversed(shape):
        leaf = (leaf, extent)
    return leaf


def strides(shape, size=4, alignment=4):
    """Default fixed layout, starting with a scalar of the given padded size."""
    inner_first = []
    for extent in reversed(shape):
        inner_first.append(size)
        size = extent * size if extent else alignment
    return size, tuple(reversed(inner_first))


def project(shape, expressions):
    """Take a sequence of typed index thunks. Do not evaluate past a failed axis."""
    if len(shape) != len(expressions):
        raise ValueError("expected one index per axis")
    _, steps = strides(shape)
    offset = 0
    for axis, (extent, step, evaluate) in enumerate(zip(shape, steps, expressions)):
        index = evaluate()
        if not 0 <= index < extent:
            raise IndexError(axis)
        offset += step * index
    return offset


def consume(n, stop, handed_off):
    """Partition ownership at early exit. Yield cleanup actions in a legal order."""
    cursor = 0
    try:
        while cursor < n:
            current = cursor
            cursor += 1
            if current in handed_off:
                yield "transfer", current
            else:
                yield "drop", current
            if current == stop:
                break
    finally:
        for i in range(cursor, n):
            yield "drop", i


@dataclass(frozen=True)
class Lease:
    # All aliases of a resource use its backing coordinates and a common timeline.
    storage: str
    first: int
    end: int
    write: bool
    release: str


def available(leases, observed, storage, first, end, write=True):
    """Can this access start after the observed release events?"""
    for loan in leases:
        if loan.storage != storage or loan.release in observed:
            continue
        overlap = max(first, loan.first) < min(end, loan.end)
        if overlap and (write or loan.write):
            return False
    return True


def cleanup(trace):
    """Follow owners, moves and verified events to the full-expression boundary."""
    owned = []
    leases = []
    observed = set()
    for action, arg in trace:
        if action == "construct":
            owned.append(arg)
        elif action == "move":
            owned.remove(arg)
        elif action == "submit":
            leases.append(arg)
        elif action == "release":
            observed.add(arg)
        elif action not in ("ack", "timeout", "cancel_request", "discard_handle"):
            raise ValueError(action)
    # This trace assumes all remaining objects expire together, each with a
    # nonempty lease on a live mapping. Transfer passes obligations to a new owner.
    for loan in leases:
        if loan.storage in owned and loan.release not in observed:
            raise ValueError("outstanding lease on " + loan.storage)
    return list(reversed(owned))


class ArrayValues(unittest.TestCase):
    def test_signature_identity(self):
        full = nested(nested("i32", (3,)), (2,))
        short = nested("i32", (2, 3))
        self.assertEqual(full, short)
        self.assertNotEqual(short, nested("i32", (3, 2)))
        keys = {(mode, t) for mode, t in product(("value", "ref", "ref mut"),
                                                (full, short))}
        self.assertEqual(len(keys), 3)

    def test_empty_rows(self):
        self.assertEqual(strides((0,)), (4, (4,)))
        self.assertEqual(strides((16, 0)), (64, (4, 4)))
        self.assertEqual(strides((0, 16)), (4, (64, 4)))
        with self.assertRaises(IndexError):
            project((16, 0), (lambda: 15, lambda: 0))

    def test_projection_order(self):
        trace = []

        def index(i):
            return lambda: trace.append(i) or i

        for y, x, failed in ((0, 9, 1), (33, 1, 0), (-1, 8, 0)):
            trace.clear()
            with self.assertRaises(IndexError) as error:
                project((33, 9), (index(y), index(x)))
            self.assertEqual(error.exception.args, (failed,))
            self.assertEqual(trace, [y, x][:failed + 1])
        self.assertEqual(project((33, 9), (index(1), index(0))), 36)

    def test_full_footprint(self):
        size, steps = strides((33, 9))
        self.assertEqual((size, steps), (1188, (36, 4)))
        starts = [project((33, 9), (lambda: y, lambda: x))
                  for y, x in product(range(33), range(9))]
        self.assertEqual(starts, list(range(0, size, 4)))
        rows = (0, 1, 2, 4, 8, 16, 32)
        self.assertEqual([gcd(64, starts[y * 9]) for y in rows],
                         [64, 4, 8, 16, 32, 64, 64])
        self.assertEqual((gcd(64, starts[-1]), size - starts[-1]), (32, 4))
        self.assertGreater(starts[-1] + 32, size)

    def test_element_equality(self):
        def equal(a, b):
            if len(a) != len(b):
                raise TypeError("different array extents")
            return all(x == y for x, y in zip(a, b))

        with self.assertRaises(TypeError):
            equal([], [0])
        self.assertTrue(equal([], []))
        self.assertTrue(equal([0.0], [-0.0]))
        self.assertNotEqual(pack("f", 0.0), pack("f", -0.0))
        values = [float("nan")]
        self.assertFalse(equal(values, values))

        class Unreachable:
            def __eq__(self, other):
                raise AssertionError("compared after first mismatch")

        self.assertFalse(equal([0, Unreachable()], [1, Unreachable()]))

    def test_consuming_traversal(self):
        for n in range(9):
            for stop, mask in product(range(n + 1), range(1 << n)):
                moved = {i for i in range(n) if mask & (1 << i)}
                events = list(consume(n, stop, moved))
                self.assertEqual(sorted(i for _, i in events), list(range(n)))
                self.assertEqual({i for kind, i in events if kind == "transfer"},
                                 {i for i in moved if i <= stop})


class LifetimeTraces(unittest.TestCase):
    copy = Lease("A", 0, 1024, False, "dma.input_released")
    other = Lease("A", 512, 1024, False, "reader.completed")
    private = Lease("copy", 0, 1024, True, "gpu.completed")

    def test_reverse_construction_order(self):
        trace = [("construct", x) for x in ("A", "B", "C")]
        self.assertEqual(cleanup(trace), ["C", "B", "A"])
        self.assertEqual(cleanup(trace + [("move", "B")]), ["C", "A"])

    def test_same_expression_join(self):
        trace = [("construct", "A"), ("submit", self.copy)]
        self.assertEqual(cleanup(trace + [("release", self.copy.release)]), ["A"])
        with self.assertRaisesRegex(ValueError, "outstanding lease"):
            cleanup(trace)  # A release in the next statement would come too late.
        for event in ("ack", "timeout", "cancel_request", "discard_handle"):
            with self.assertRaisesRegex(ValueError, "outstanding lease"):
                cleanup(trace + [(event, "dma")])

    def test_copy_release_before_kernel_completion(self):
        loans = [self.copy, self.private]
        done = {self.copy.release}
        self.assertFalse(available(loans, set(), "A", 0, 1024))
        self.assertTrue(available(loans, done, "A", 0, 1024))
        self.assertFalse(available(loans, done, "copy", 0, 1024, write=False))
        done.add(self.private.release)
        self.assertTrue(available(loans, done, "copy", 0, 1024, write=False))

    def test_all_overlapping_readers(self):
        loans = [self.copy, self.other]
        self.assertTrue(available(loans, set(), "A", 0, 1024, write=False))
        self.assertTrue(available(loans, set(), "A", 1024, 2048))
        for first, last in ((self.copy, self.other), (self.other, self.copy)):
            done = {first.release}
            self.assertFalse(available(loans, done, "A", 0, 1024))
            self.assertEqual(available(loans, done, "A", 0, 512), last.first == 512)
            done.add(last.release)
            self.assertTrue(available(loans, done, "A", 0, 1024))


if __name__ == "__main__":
    unittest.main()
