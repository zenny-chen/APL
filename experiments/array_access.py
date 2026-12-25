"""Python 3.8+ reference cases for AL fixed-array access.

Inputs are typed values or already classified source operations. Python's
unbounded integers supply the mathematical bounds and address oracle.
"""
from dataclasses import dataclass, replace
from itertools import product
import unittest


def guard(n, lo, hi):
    """Specialize membership using a proven inclusive range of index values."""
    if n == 0 or hi < 0 or lo >= n:
        return lambda i: False
    lower, upper = lo < 0, hi >= n
    return lambda i: (not lower or i >= 0) and (not upper or i < n)


def unsigned_literal(value, bits):
    if not 0 <= value < 1 << bits:
        raise ValueError("literal does not fit")
    return value


def fold_unsigned(operation, value, operand):
    """Return the folded index and eligibility for the literal-cast warning."""
    if operation == "cast":
        result = value % (1 << operand)
        return result, result != value
    if operation == "remainder":
        return value % operand, False
    raise ValueError(operation)


@dataclass(frozen=True)
class Cursor:
    # One backing array. All three coordinates are in elements.
    begin: int
    end: int
    pos: int

    def bounds(self, stride=1):
        return (self.begin - self.pos) * stride, (self.end - self.pos) * stride

    def offset(self, delta):
        pos = self.pos + delta
        if not self.begin <= pos <= self.end:
            raise IndexError(pos)
        return replace(self, pos=pos)

    def load(self, data):
        if not self.begin <= self.pos < self.end:
            raise IndexError(self.pos)
        return data[self.pos]


def access(n, index, optional=False):
    """Evaluate the supplied index expression once, including for an empty array."""
    i = index()
    if 0 <= i < n:
        return Cursor(i, i + 1, i)
    if optional:
        return None
    raise IndexError(i)


def replace_element(data, index, incoming):
    slot = access(len(data), index)
    old = slot.load(data)
    data[slot.pos] = incoming
    return old


class ArrayAccessCases(unittest.TestCase):
    def test_guard_elision(self):
        checked = 0
        extents = (0, 1, 127, 128, 255, 256, 257, 32768, 65536)
        for bits, signed, n in product((8, 16), (False, True), extents):
            lo = -(1 << (bits - 1)) if signed else 0
            hi = lo + (1 << bits) - 1
            accepts = guard(n, lo, hi)
            for i in range(lo, hi + 1):
                if accepts(i) != (0 <= i < n):
                    self.fail((bits, signed, n, i))
                checked += 1
        self.assertEqual(checked, 1_184_256)

    def test_same_constant_different_diagnostics(self):
        self.assertEqual(fold_unsigned("cast", 257, 8), (1, True))
        self.assertEqual(fold_unsigned("remainder", 257, 256), (1, False))
        self.assertEqual(fold_unsigned("cast", 255, 8), (255, False))
        with self.assertRaises(ValueError):
            unsigned_literal(256, 8)
        with self.assertRaises(IndexError):
            access(256, lambda: fold_unsigned("remainder", 300, 512)[0])

    def test_target_width_and_source_conversion(self):
        wide = unsigned_literal(4294967297, 64)
        with self.assertRaises(ValueError):
            unsigned_literal(wide, 32)
        with self.assertRaises(IndexError):
            access(256, lambda: wide)
        narrow, warning = fold_unsigned("cast", wide, 32)
        self.assertTrue(warning)
        self.assertEqual(access(256, lambda: narrow).pos, 1)
        same, warning = fold_unsigned("cast", wide, 64)
        self.assertFalse(warning)
        self.assertIsNone(access(256, lambda: same, optional=True))

    def test_arithmetic_and_displacement(self):
        self.assertEqual(access(256, lambda: (255 + 1) % 256).pos, 0)
        with self.assertRaises(IndexError):
            access(256, lambda: 255 + 1)
        base = (1 << 32) - 512
        last = access(256, lambda: 255)
        displacement = last.pos * 4
        self.assertEqual(displacement, 1020)
        self.assertEqual(base + displacement, (1 << 32) + 508)

    def test_optional_and_empty(self):
        for n, i in ((0, 0), (3, -1), (3, 0), (3, 2), (3, 3)):
            values = iter([i, 42])
            slot = access(n, lambda: next(values), optional=True)
            self.assertEqual(next(values), 42)
            self.assertEqual(slot, Cursor(i, i + 1, i) if i in range(n) else None)
        with self.assertRaises(IndexError):
            Cursor(0, 0, 0).offset(0).load([])

    def test_shared_position_distinct_loans(self):
        data = range(256)
        p = access(len(data), lambda: 5, optional=True)
        q = Cursor(0, len(data), 0).offset(5)
        self.assertEqual(p.pos, q.pos)
        self.assertEqual(p.bounds(), (0, 1))
        self.assertEqual(q.bounds(), (-5, 251))
        self.assertEqual(p.bounds(4), (0, 4))
        self.assertEqual(q.bounds(4), (-20, 1004))
        end = p.offset(1)
        with self.assertRaises(IndexError):
            end.load(data)
        self.assertEqual(end.offset(-1).load(data), 5)
        with self.assertRaises(IndexError):
            p.offset(-1)
        self.assertEqual(q.offset(-1).load(data), 4)
        self.assertEqual(q.offset(1).load(data), 6)

    def test_replacement_preserves_slot(self):
        first, incoming = object(), object()
        data = [first]
        for i in (-1, 1):
            with self.assertRaises(IndexError):
                replace_element(data, lambda: i, incoming)
            self.assertEqual(data, [first])
        self.assertIs(replace_element(data, lambda: 0, incoming), first)
        self.assertEqual(data, [incoming])


if __name__ == "__main__":
    unittest.main()
